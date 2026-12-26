# Task preview | Python attribute conversion

This development task uses the original broken source. Both complete implementations passed 94 checks twice. The text below is the exact solver request. See [verification](remaining-files.md) for the protocol.

```text
Project python-attrs/attrs on Python 3.12

Repair attrs converter pipelines on initialization and later assignment. A Converter instance must be callable with (value, instance, field). Its wrapped callable receives value, followed by the actual instance when takes_self is true and then the actual attribute when takes_field is true. Preserve argument order and identity and support all four combinations. Keep converter pickling, including a usable named __call__ method with the same name after round trip. Pipelines may interleave ordinary single-value callables and Converter objects. Apply them in order to each previous result, carrying the same context. A plain converter must still receive just the value. setters.convert must supply all three arguments to a Converter, including one provided by a custom adapter, and must still work with no converter. Preserve the normal validation order, user exceptions and the existing Python package API.

Edit only src/attr/_make.py, src/attr/setters.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 1200 seconds.
```
