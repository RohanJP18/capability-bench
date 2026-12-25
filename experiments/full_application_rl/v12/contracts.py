"""Hand-written, deterministic boundary cases. All expressions execute in Docker."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Contract:
    repo: str
    path: str
    function: str
    good: str
    alternate: str
    faults: tuple[str, ...]
    requirement: str
    cases: tuple

    @property
    def key(self):
        return self.repo + "." + self.function

    @property
    def module(self):
        return (
            self.path.removeprefix("src/")
            .removesuffix(".py")
            .removesuffix("/__init__")
            .replace("/", ".")
        )


def catalog():
    out = []

    def add(fn, good, alt, bad, rule, *cases):
        out.append(Contract(repo, path, fn, good, alt, tuple(bad.split("|")), rule, cases))

    repo, path = "toolz", "toolz/itertoolz.py"
    add(
        "take",
        "seq, n)",
        "seq, 0, n)",
        "seq, n+1)|seq, max(0,n-1))|seq, 1, n)",
        "Take at most the first n elements in order.",
        ("list(m.take(2,'abc'))", ["a", "b"]),
        ("list(m.take(0,'XYZ'))", []),
        ("list(m.take(1,iter([8,2])))", [8]),
        ("list(m.take(5,[]))", []),
    )
    add(
        "tail",
        "seq[-n:]",
        "seq[slice(-n,None)]",
        "seq[-n-1:]|seq[-n+1:]|seq[:n]",
        "Return the last n values, preserving the sequence type where possible.",
        ("m.tail(2,'abcd')", "cd"),
        ("m.tail(1,[2,5,6])", [6]),
        ("m.tail(2,iter([2,8,9]))", (8, 9)),
        ("m.tail(3,[])", []),
    )
    add(
        "drop",
        "seq, n, None",
        "seq, n, None, 1",
        "seq, n+1, None|seq, max(0,n-1), None|seq, None, n",
        "Skip the first n values, then yield the remaining values.",
        ("list(m.drop(1,[4,9,2]))", [9, 2]),
        ("list(m.drop(0,'x'))", ["x"]),
        ("list(m.drop(2,iter([2,3,4])))", [4]),
        ("list(m.drop(2,[]))", []),
    )
    add(
        "take_nth",
        "seq, 0, None, n",
        "seq, None, None, n",
        "seq, 1, None, n|seq, 0, None, n+1|seq, 0, None, 1",
        "Start at index zero and keep every nth item.",
        ("list(m.take_nth(2,range(5)))", [0, 2, 4]),
        ("list(m.take_nth(3,iter('abcdef')))", ["a", "d"]),
        ("list(m.take_nth(1,[1]))", [1]),
        ("list(m.take_nth(1,[]))", []),
    )
    add(
        "nth",
        "return seq[n]",
        "return seq.__getitem__(n)",
        "return seq[n+1]|return seq[n-1]|return seq[0]",
        "Index sequences and iterators using the same zero-based convention.",
        ("m.nth(1,'abc')", "b"),
        ("m.nth(0,[3,4])", 3),
        ("m.nth(2,(5,6,7,8))", 7),
        ("m.nth(1,iter([1,4]))", 4),
    )
    add(
        "cons",
        "[el], seq",
        "(el,), seq",
        "seq, [el]|[el, el], seq|[], seq",
        "Prepend exactly one item without flattening that item.",
        ("list(m.cons(1,[2]))", [1, 2]),
        ("list(m.cons('a',iter('bc')))", ["a", "b", "c"]),
        ("list(m.cons([],[]))", [[]]),
        ("list(m.cons(0,[0,1]))", [0, 0, 1]),
    )
    add(
        "count",
        "return len(seq)",
        "return seq.__len__()",
        "return len(seq)+1|return max(0,len(seq)-1)|return int(bool(seq))",
        "Count every element including repeated values and falsy values.",
        ("m.count([0,0,5])", 3),
        ("m.count('')", 0),
        ("m.count([1,2])", 2),
        ("m.count(iter([1,2]))", 2),
    )
    add(
        "sliding_window",
        "tee(seq, n)",
        "tee(iter(seq), n)",
        "tee(seq, n+1)|tee(seq, max(1,n-1))|tee(seq, 1)",
        "Produce all contiguous windows of exactly n items.",
        ("list(m.sliding_window(2,'abc'))", [("a", "b"), ("b", "c")]),
        ("list(m.sliding_window(3,range(3)))", [(0, 1, 2)]),
        ("list(m.sliding_window(1,[]))", []),
        ("list(m.sliding_window(2,iter([5,4])))", [(5, 4)]),
    )
    repo, path = "more", "more_itertools/recipes.py"
    add(
        "take",
        "islice(iterable, n)",
        "islice(iterable, 0, n)",
        "islice(iterable, n+1)|islice(iterable, max(n-1,0))|islice(iterable, 1, n)",
        "Collect a bounded prefix as a list.",
        ("m.take(2,range(4))", [0, 1]),
        ("m.take(1,iter('ab'))", ["a"]),
        ("m.take(0,[4])", []),
        ("m.take(2,[])", []),
    )
    add(
        "nth",
        "iterable, n, None",
        "iterable, n, None, 1",
        "iterable, n+1, None|iterable, max(n-1,0), None|iterable, 0, None",
        "Return the indexed item or the supplied default on exhaustion.",
        ("m.nth('abc',1)", "b"),
        ("m.nth(iter([3,1,7]),2)", 7),
        ("m.nth([],2,5)", 5),
        ("m.nth('xyz',0)", "x"),
    )
    add(
        "ncycles",
        "tuple(iterable), n",
        "list(iterable), n",
        "tuple(iterable), n+1|tuple(iterable), max(0,n-1)|tuple(iterable), 1",
        "Repeat the whole input n times, including single-use iterators.",
        ("list(m.ncycles('ab',2))", list("abab")),
        ("list(m.ncycles([1],0))", []),
        ("list(m.ncycles(iter([3]),3))", [3, 3, 3]),
        ("list(m.ncycles([],1))", []),
    )
    add(
        "powerset",
        "range(len(s) + 1)",
        "range(0, 1 + len(s))",
        "range(len(s))|range(1,len(s)+1)|range(0,len(s)+1,2)",
        "Enumerate every subset in increasing order of size, including the empty and full sets.",
        ("list(m.powerset('ab'))", [(), ("a",), ("b",), ("a", "b")]),
        ("list(m.powerset([]))", [()]),
        ("list(m.powerset([1]))", [(), (1,)]),
        ("len(list(m.powerset(range(3))))", 8),
    )
    add(
        "polynomial_derivative",
        "reversed(range(1, n))",
        "range(n-1,0,-1)",
        "range(1,n)|reversed(range(0,n))|reversed(range(2,n))",
        "Differentiate descending coefficients. Omit the constant term.",
        ("m.polynomial_derivative([2,3,4])", [4, 3]),
        ("m.polynomial_derivative([1,2,3,4])", [3, 4, 3]),
        ("m.polynomial_derivative([7])", []),
        ("m.polynomial_derivative([])", []),
    )
    add(
        "polynomial_eval",
        "reversed(range(n))",
        "range(n-1,-1,-1)",
        "range(n)|reversed(range(1,n+1))|reversed(range(max(0,n-1)))",
        "Evaluate coefficients in descending order, including constant and empty polynomials.",
        ("m.polynomial_eval([2,3],4)", 11),
        ("m.polynomial_eval([1,0,3],2)", 7),
        ("m.polynomial_eval([],2)", 0),
        ("m.polynomial_eval([3],0)", 3),
    )
    path = "more_itertools/more.py"
    add(
        "ilen",
        "repeat(1)",
        "repeat(True)",
        "repeat(0)|repeat(2)|repeat(-1)",
        "Count a one-pass iterator irrespective of the truth values it yields.",
        ("m.ilen(iter([0,1,0]))", 3),
        ("m.ilen('abcde')", 5),
        ("m.ilen([])", 0),
        ("m.ilen([None])", 1),
    )
    add(
        "repeat_each",
        "repeat(n)",
        "repeat(int(n))",
        "repeat(n+1)|repeat(max(0,n-1))|repeat(1)",
        "Repeat each item n times before advancing to the next item.",
        ("list(m.repeat_each('ab',2))", list("aabb")),
        ("list(m.repeat_each([2],0))", []),
        ("list(m.repeat_each(iter([7]),3))", [7] * 3),
        ("list(m.repeat_each([],2))", []),
    )
    add(
        "sliced",
        "count(0, n)",
        "count(start=0,step=n)",
        "count(1,n)|count(0,n+1)|count(0,1)",
        "Return disjoint slices, keeping the final short slice.",
        ("list(m.sliced('abcde',2))", ["ab", "cd", "e"]),
        ("list(m.sliced([0,1,2,3],3))", [[0, 1, 2], [3]]),
        ("list(m.sliced('',1))", []),
        ("list(m.sliced('x',1))", ["x"]),
    )
    add(
        "difference",
        "map(func, b, a)",
        "map(lambda x,y: func(x,y), b, a)",
        "map(func,a,b)|map(func,b,b)|map(func,a,a)",
        "Compute each item minus its predecessor. Preserve the first item by default.",
        ("list(m.difference([3,8,6]))", [3, 5, -2]),
        ("list(m.difference(iter([2,6])))", [2, 4]),
        ("list(m.difference([]))", []),
        ("list(m.difference([9]))", [9]),
    )
    add(
        "mark_ends",
        "first = True",
        "first = bool(1)",
        "first = False|first = None|first = 0",
        "Annotate each item with booleans identifying the first and last positions.",
        ("list(m.mark_ends([4]))", [(True, True, 4)]),
        ("list(m.mark_ends('ab'))", [(True, False, "a"), (False, True, "b")]),
        ("list(m.mark_ends([]))", []),
    )
    add(
        "interleave_evenly",
        "if not dims:",
        "if dims == 0:",
        "if dims < 0:|if dims <= 1:|if dims == 1:|if dims == 2:",
        "Interleaving zero streams should produce an empty iterator. Preserve nonempty streams.",
        ("list(m.interleave_evenly([]))", []),
        ("list(m.interleave_evenly([],lengths=[]))", []),
        ("list(m.interleave_evenly([[1,2]]))", [1, 2]),
        ("list(m.interleave_evenly([[1],[2]]))", [1, 2]),
    )
    repo, path = "boltons", "boltons/iterutils.py"
    add(
        "split_iter",
        "yield list(src)",
        "yield [*src]",
        "yield [src]|yield []|yield list(src)[1:]",
        "With zero splits, emit a single flat group of all original values, "
        "even from a one-pass iterator.",
        ("m.split([1,None,2],maxsplit=0)", [[1, None, 2]]),
        ("m.split(iter([3,4]),maxsplit=0)", [[3, 4]]),
        ("m.split([],maxsplit=0)", [[]]),
        ("m.split([1,None,2])", [[1], [2]]),
    )
    add(
        "pairwise",
        "src, 2, fill=end",
        "src, size=2, fill=end",
        "src, 3, fill=end|src, 1, fill=end|src, 4, fill=end",
        "Return adjacent pairs. Exclude incomplete trailing pairs by default.",
        ("m.pairwise('abc')", [("a", "b"), ("b", "c")]),
        ("m.pairwise([1,2])", [(1, 2)]),
        ("m.pairwise([])", []),
        ("m.pairwise([1])", []),
    )
    add(
        "first",
        "filter(key, iterable)",
        "(v for v in iterable if (key or bool)(v))",
        "iter(iterable)|filter(key, list(iterable)[1:])|iter(reversed(list(filter(key,iterable))))",
        "Return the first matching item or the default. Without a key use truthiness.",
        ("m.first([0,3,4])", 3),
        ("m.first([4,7])", 4),
        ("m.first([0,8,6])", 8),
        ("m.first([],9)", 9),
        ("m.first([0,0],2)", 2),
    )
    add(
        "same",
        "val == ref",
        "ref == val",
        "val != ref|val == val|False",
        "All values must equal the reference or the first element if no reference is supplied.",
        ("m.same([1,1])", True),
        ("m.same([1,2])", False),
        ("m.same([2,2,2])", True),
        ("m.same([])", True),
        ("m.same([4,3,3])", False),
    )
    add(
        "chunked",
        "chunk_iter, count",
        "chunk_iter, 0, count",
        "chunk_iter, count+1|chunk_iter, max(0,count-1)|chunk_iter, 1, count",
        "Honor the maximum number of groups separately from group size.",
        ("m.chunked([1,2,3,4],2,count=1)", [[1, 2]]),
        ("m.chunked([1,2,3],1,count=2)", [[1], [2]]),
        ("m.chunked([],3)", []),
        ("m.chunked([1,2,3],2)", [[1, 2], [3]]),
    )
    path = "boltons/strutils.py"
    add(
        "a10n",
        "len(string) < 3",
        "len(string) <= 2",
        "len(string) <= 3|len(string) < 5|len(string) < 2",
        "Abbreviate words of three or more characters using the first character, "
        "interior count and last character.",
        ("m.a10n('abc')", "a1c"),
        ("m.a10n('cat')", "c1t"),
        ("m.a10n('of')", "of"),
        ("m.a10n('to')", "to"),
        ("m.a10n('local')", "l3l"),
        ("m.a10n('book')", "b2k"),
    )
    add(
        "ordinalize",
        "numstr[-2] == '1'",
        "numstr[-2:-1] == '1'",
        "numstr[-2] == '2'|numstr[-2] == '0'|numstr[-2] == '3'",
        "Use the English teen exception for ordinal suffixes even above 100.",
        ("m.ordinalize(11)", "11th"),
        ("m.ordinalize(112)", "112th"),
        ("m.ordinalize(23)", "23rd"),
        ("m.ordinalize(1)", "1st"),
        ("m.ordinalize(13)", "13th"),
    )
    repo, path = "inflection", "inflection/__init__.py"
    add(
        "dasherize",
        "word.replace('_', '-')",
        "'-'.join(word.split('_'))",
        "word.replace('_',' ')|word.replace('_','')|word.replace('_','-',1)",
        "Convert every underscore to a dash without collapsing runs.",
        ("m.dasherize('one_two_three')", "one-two-three"),
        ("m.dasherize('a__b')", "a--b"),
        ("m.dasherize('abc')", "abc"),
        ("m.dasherize('_x_')", "-x-"),
    )
    add(
        "ordinal",
        "(11, 12, 13)",
        "range(11,14)",
        "(11,12)|(11,13)|(12,13)|(11,)|()",
        "Use th for 11, 12 and 13 in the final two digits, even for negative integers.",
        *((f"m.ordinal({n})", "th") for n in [11, 12, 13, 111, 112, -113]),
        ("m.ordinal(21)", "st"),
    )
    add(
        "ordinalize",
        "ordinal(number)",
        "ordinal(int(number))",
        "ordinal(number+1)|ordinal(number-1)|ordinal(0)",
        "Append the correct English suffix to the original integer.",
        ("m.ordinalize(1)", "1st"),
        ("m.ordinalize(22)", "22nd"),
        ("m.ordinalize(13)", "13th"),
        ("m.ordinalize(103)", "103rd"),
    )
    add(
        "humanize",
        "word.replace('_', ' ')",
        "' '.join(word.split('_'))",
        "word.replace('_','-')|word.replace('_','')|word.replace('_',' ',1)",
        "Format field names as sentence labels, removing a trailing id "
        "and separating words with spaces.",
        ("m.humanize('top_line_cost_id')", "Top line cost"),
        ("m.humanize('user_display_name')", "User display name"),
        ("m.humanize('age')", "Age"),
    )
    add(
        "underscore",
        'word.replace("-", "_")',
        '"_".join(word.split("-"))',
        'word.replace("-"," ")|word.replace("-","")|word.replace("-","_",1)',
        "Normalize dashed and CamelCase names to lowercase underscore form.",
        ("m.underscore('One-Two-Three')", "one_two_three"),
        ("m.underscore('a-b-c')", "a_b_c"),
        ("m.underscore('OrderId')", "order_id"),
    )
    repo, path = "humanize", "src/humanize/number.py"
    add(
        "ordinal",
        "(11, 12, 13)",
        "range(11,14)",
        "(11,12)|(11,13)|(12,13)|(11,)|()",
        "Format numeric teen ordinals with th even for values above 100.",
        *((f"m.ordinal({n})", str(n) + "th") for n in [11, 12, 13, 111, 112, 113]),
        ("m.ordinal(21)", "21st"),
    )
    add(
        "apnumber",
        "0 <= value < 10",
        "value in range(10)",
        "0 < value < 10|0 <= value < 9|0 <= value < 8|0 < value < 9",
        "Spell out the numbers zero through nine. Leave larger numbers in decimal form.",
        ("m.apnumber(0)", "zero"),
        ("m.apnumber('0')", "zero"),
        ("m.apnumber(9)", "nine"),
        ("m.apnumber('9')", "nine"),
        ("m.apnumber(10)", "10"),
    )
    add(
        "intword",
        "value < powers[0]",
        "value < min(powers)",
        "value < powers[1]|value <= powers[0]|value < powers[0]*2",
        "Switch from digits to a named magnitude at the first configured power.",
        ("m.intword(1000000)", "1.0 million"),
        ("m.intword(-1000000)", "-1.0 million"),
        ("m.intword(1500000)", "1.5 million"),
        ("m.intword(41)", "41"),
        ("m.intword(3000000)", "3.0 million"),
    )
    return {c.key: c for c in out}
