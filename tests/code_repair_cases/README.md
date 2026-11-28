# Isolated code-repair challenges

`cases.json` holds four defective Python modules, their operator contracts and
public reproduction checks. These are data, not importable application modules.
There is no expected patch, repair template, replacement lookup or repair rule.

`hidden_checks.json` contains independent acceptance checks keyed by case ID.
The investigation/model payload must exclude this file and its contents. Freeze
the checks before requesting a proposal; execute them only in the isolated test
runner. Do not modify checks to accommodate a proposed repair.

All scenarios use synthetic website, shop or hotel data. They require only the
Python standard library, use no external service or credentials, and must never
be deployed as customer code. Passing these cases demonstrates only the measured
fixture contracts, not general diagnostic or production compatibility guarantees.
