# Task preview | SQL expression evaluation

This development task uses the original broken source. Both complete implementations passed 612 checks twice. The text below is the exact solver request. See [verification](remaining-files.md) for the protocol.

```text
Project sqlalchemy/sqlalchemy on Python 3.12

Extend SQLAlchemy's custom SQL operators to support optional python_impl on Operators.op, Operators.bool_op and operators.custom_op. Preserve SQL expression building for SQL operands, including hybrid properties and operator precedence, comparison status and return types. With plain Python values call the implementation with the original operands in order. A missing implementation must raise sqlalchemy.exc.InvalidRequestError with "Custom operator '<op>' can't be used with plain Python objects unless it includes the 'python_impl' parameter." In ORM EvaluatorCompiler, evaluate custom operators with python_impl, including inside comparisons and combinations, propagate SQL nulls before calling Python implementations, and reject unsupported operators. For a missing implementation raise evaluator.UnevaluatableError when compiling with "Custom operator '<op>' can't be evaluated in Python unless it specifies a callable using `.python_impl`." Support mapped string concatenation, startswith, endswith and hybrid expressions. EvaluatorCompiler.process should accept additional criteria as an implicit AND. Preserve the existing comparison, boolean, null, tuple and membership behavior and fail clearly on unsupported operations.

Edit only lib/sqlalchemy/orm/evaluator.py, lib/sqlalchemy/sql/operators.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 1200 seconds.
```
