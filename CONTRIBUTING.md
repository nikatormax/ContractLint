# Contributing to ContractLint

Use Python 3.11 or 3.12 and the [setup instructions](README.en.md). Run the full suite with `python -m pytest -q`.

## Proposing a change

1. Describe the observed and expected behavior using a short synthetic example. Include the profile, review perspective and file type.
2. Create a branch. For rule changes add a positive and a negative case in tests. Check both languages when adding findings or controls.
3. Run the sample contracts in examples/. The services example should flag conflicting deadlines. The supply example should pass the current general and delivery checks.
4. Open a pull request explaining the change, remaining limitations and tests run.

Never include customer documents, identifiers, secrets or unredacted screenshots. Follow [SECURITY.md](SECURITY.md) for sensitive reports.

## Windows installer

From the root on Windows x64 with Python and the .NET Framework C# compiler, run `python packaging/build.py`. The build bundles uv 0.14.0 and its licenses. Run `dist\ContractLint-Setup-x64.exe --test` from a temporary directory to install in a unique subdirectory without creating shortcuts or starting the application. The test requires network access.
