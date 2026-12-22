"""Canonical Qwen3 commands. Only filenames and current line counts shape the trie."""

from functools import cache, lru_cache

# Payload token classes. Qwen often joins a separator and the first payload word.
_BAD, _EOS, _SP, _SP_TEXT, _WS, _TEXT, _LF, _LF_TEXT, _BLOCK_WS, _BLOCK_TEXT = range(10)


def _kind(text):
    if not text or "\0" in text:
        return _BAD
    if text.startswith("\n"):
        return _LF if text.isspace() else _LF_TEXT
    if "\n" in text or "\r" in text:
        return _BLOCK_WS if text.isspace() else _BLOCK_TEXT
    if text.startswith(" "):
        return _SP if text.isspace() else _SP_TEXT
    return _WS if text.isspace() else _TEXT


@lru_cache(maxsize=1)
def _vocabulary(tok):
    """Classify Qwen's byte-level vocabulary once per fixed offline tokenizer."""
    from transformers.models.qwen2.tokenization_qwen2 import bytes_to_unicode

    vocab = tok.get_vocab()
    encoder = bytes_to_unicode()
    decoder = {c: b for b, c in encoder.items()}
    kinds = bytearray(len(tok))
    special = set(tok.all_special_ids)
    for word, token in vocab.items():
        if token not in special:
            raw = bytes(decoder[c] for c in word)
            kinds[token] = _kind(raw.decode(errors="replace"))
    kinds[tok.eos_token_id] = _EOS

    # A whitespace code point can span several tokens. Separately decoding the
    # pieces of e.g. U+2002 produces replacement characters and admits empty edits.
    # Keep the partial UTF-8 prefix only while the payload is still blank.
    fragments = set()
    for code in range(128, 0x3001):
        if not chr(code).isspace():
            continue
        raw = chr(code).encode()
        for i in range(len(raw)):
            for j in range(i + 1, len(raw) + 1):
                if not i and j == len(raw):
                    continue  # The whole code point is handled by _kind.
                for sep in (b"", b" ") if not i else (b"",):
                    word = "".join(encoder[b] for b in sep + raw[i:j])
                    if word in vocab:
                        tail = raw[:j] if j < len(raw) else b""
                        fragments.add((raw[:i], vocab[word], tail))
    return kinds, sorted(fragments)


def _shape(files):
    return tuple(sorted((name, len(text.splitlines())) for name, text in files.items()))


@lru_cache(maxsize=512)
def _encode(tok, text):
    return tuple(tok.encode(text, add_special_tokens=False))


class _Trie:
    """A node has exact token edges plus defaults for the payload classes."""

    def __init__(self, tok, shapes):
        self.kinds, fragments = _vocabulary(tok)
        self.edges = []
        self.defaults = []
        self.node()  # State zero always means rejection.
        self.done = self.node()
        end = self.node()
        self.defaults[end][_EOS] = self.done

        line, body = self.node(), self.node()
        for start, multiline in ((line, False), (body, True)):
            blank, text = self.node(), self.node()
            self.defaults[text][_EOS] = self.done
            for kind in range(_SP, _BLOCK_TEXT + 1):
                if not multiline and kind >= _LF:
                    continue
                space = kind in (_SP, _WS, _LF, _BLOCK_WS)
                self.defaults[blank][kind] = blank if space else text
                self.defaults[text][kind] = text
                if kind in ((_LF, _LF_TEXT) if multiline else (_SP, _SP_TEXT)):
                    self.defaults[start][kind] = blank if space else text
            pending = {b"": blank}
            for prefix, token, tail in fragments:
                for part in (prefix, tail):
                    if part not in pending:
                        pending[part] = self.node(text)
                self.edges[pending[prefix]][token] = pending[tail]
                if not multiline and self.kinds[token] == _SP_TEXT:
                    self.edges[start][token] = pending[tail]

        # Qwen3 encodes each decimal digit separately. Share identical suffix
        # branches so even a large file doesn't require one state per line.
        digits = [_encode(tok, str(d))[0] for d in range(10)]
        (sep,) = _encode(tok, " ")

        @cache
        def numbers(bound, place, target, first=True):
            if not place:
                return target
            node = self.node(None if first else target)
            for d in range(int(first), 10):
                # A shorter number may finish even when its full-width extension
                # exceeds the bound. Example: for 12, "2" is legal but "20" isn't.
                remaining = bound - d * place
                if place == 1 and remaining < 0:
                    break
                limit = max(-1, min(place - 1, remaining))
                self.edges[node][digits[d]] = numbers(limit, place // 10, target, False)
            return node

        def header(root, text, target=None):
            node = root
            for token in _encode(tok, text):
                if token not in self.edges[node]:
                    self.edges[node][token] = self.node()
                node = self.edges[node][token]
            if target is not None:
                self.defaults[node] = self.defaults[target]
                self.edges[node].update(self.edges[target])
            return node

        roots = {}
        for shape in dict.fromkeys(shapes):
            root = roots[shape] = self.node()
            for command in ("ls", "diff", "submit", "test"):
                header(root, command, end)
            for command in ("run", "find"):
                header(root, command, line)
            for name, count in shape:
                header(root, "write " + name, body)
                if count:
                    place = 10 ** (len(str(count)) - 1)
                    read = header(root, "read " + name, end)
                    edit = header(root, "edit " + name)
                    self.edges[read][sep] = numbers(count, place, end)
                    self.edges[edit][sep] = numbers(count, place, line)
        self.starts = [roots[shape] for shape in shapes]

    def node(self, like=None):
        self.edges.append({} if like is None else self.edges[like].copy())
        self.defaults.append([0] * 10 if like is None else self.defaults[like])
        return len(self.edges) - 1

    def device_tables(self, device, width):
        import torch

        # Split out exact trie tokens from the ten broad classes. A full
        # states-by-vocabulary matrix would dwarf the command grammar.
        exact = sorted({token for edges in self.edges for token in edges})
        kinds = self.kinds + bytearray(width - len(self.kinds))
        columns = torch.frombuffer(kinds, dtype=torch.uint8).long()
        columns[exact] = torch.arange(len(exact)) + 10
        rows = [
            base + [edges.get(t, base[kinds[t]]) for t in exact]
            for edges, base in zip(self.edges, self.defaults, strict=True)
        ]
        transitions = torch.tensor(rows, device=device)
        allowed = transitions.ne(0)
        # HF replaces sampled tokens in finished slots with padding. Keep the
        # softmax finite in these slots without allowing post-EOS replay data.
        allowed[self.done, _EOS] = True
        transitions[self.done] = self.done
        return columns.to(device), transitions, allowed, torch.tensor(self.starts, device=device)


@lru_cache(maxsize=32)
def _single(tok, shape):
    return _Trie(tok, [shape])


def validate(tok, files: dict[str, str], ids: list[int]) -> bool:
    """Check a nonempty generated prefix. The caller verifies cap vs. EOS."""
    trie = _single(tok, _shape(files))
    state = trie.starts[0]
    for token in ids:
        if type(token) is not int or not 0 <= token < len(trie.kinds):
            return False
        state = trie.edges[state].get(token, trie.defaults[state][trie.kinds[token]])
        if not state:
            return False
    return bool(ids)


class Processor:
    """Transformers LogitsProcessor protocol, one instance per fixed-order sample batch."""

    def __init__(self, tok, files: list[dict[str, str]], prompt_width: int):
        self.trie = _Trie(tok, [_shape(f) for f in files])
        self.prompt_width = prompt_width
        self.width = None

    def __call__(self, input_ids, scores):
        width = input_ids.shape[1]
        if width < self.prompt_width or scores.shape[0] != len(self.trie.starts):
            raise ValueError("invalid command batch")
        if self.width is None:
            self.columns, self.transitions, self.allowed, self.starts = self.trie.device_tables(
                scores.device, scores.shape[1]
            )
        # Normal sampling advances one token per call. All state and masking
        # operations stay on the device; no generated IDs are copied to Python.
        if self.width != width - 1:
            self.state = self.starts
            self.width = self.prompt_width
        for pos in range(self.width, width):
            self.state = self.transitions[self.state, self.columns[input_ids[:, pos]]]
        self.width = width
        return scores.masked_fill(~self.allowed[self.state[:, None], self.columns], -float("inf"))
