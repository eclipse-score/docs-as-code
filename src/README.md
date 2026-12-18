<!-- ----------------------------------------------------------------------------
  Copyright (c) 2026 Contributors to the Eclipse Foundation

  See the NOTICE file(s) distributed with this work for additional
  information regarding copyright ownership.

  This program and the accompanying materials are made available under the
  terms of the Apache License Version 2.0 which is available at
  https://www.apache.org/licenses/LICENSE-2.0

  SPDX-License-Identifier: Apache-2.0
----------------------------------------------------------------------------- -->

# S-CORE Project Tooling Development Guide

*This document is meant for *developers* of doc-as-code.*
It should be treated as a 'get-started' guide, giving you all needed information to get up and running.

## Quick Start

1. Clone the repository
2. Setup the environment
- *No Devcontainer*
    1. Install Bazelisk (version manager for Bazel)
    2. Create the Python virtual environment:
   ```bash
   bazel run //your-docs-dir:ide_support
   ```
    3. Select `.venv_docs/bin/python` as the python interpreter inside your IDE
    *Note: This virtual environment does **not** have pip, therefore `pip install` is not available.*
<br>

- *With Devcontainer (VSCode)*
    1. Click the `reopen current folder in dev container` prompt
        -  If no prompt appears: `ctrl+shift+p` => `Dev Containers: Reopen in Containers`


## Development Environment Requirements

- **Operating System**: Linux (required)
- **Core Tools**:
  - Bazel
  - Python
  - Git
  - **VSCode** (Optional)
    - Several integrations and guides are developed primarily with VS Code in mind.

Python 3.12 is the default Bazel toolchain. Python 3.14 is also supported and is
selected explicitly for compatibility checks:

```bash
bazel run --@rules_python//python/config_settings:python_version=3.14 //:ide_support
bazel test --@rules_python//python/config_settings:python_version=3.14 //...
```



### Key external tools used inside `_tooling`

1. **Bazel Build System**
   - Primary build orchestrator
   - Handles dependency management
   - Coordinates testing and documentation
   - Manages multi-repository setup

2. **Documentation Tools**
   - Sphinx with custom extensions
   - Esbonio for IDE integration
   - Real-time documentation validation

3. **Development Tools**
   - Gitlint for commit message standards
   - Pytest for testing infrastructure
   - Custom formatters and linters



## score_docs_as_code Directory Architecture

```
src/
├── extensions/       # Custom Sphinx extensions
│   ├── score_metamodel/
│   │   ├── checks/   # Sphinx-needs validation
│   │   └── tests/    # Extension test suite
│   ├── score_source_code_linker/
│   ├── score_sphinx_bundle/
│   ├── score_layout/
│   ├── score_draw_uml_funcs/
│   ├── score_plantuml.py
│   └── score_sync_toml/
├── helper_lib/       # Shared utilities
└── templates/        # HTML templates
```


Find all important Bazel commands in the [project README](/README.md)

Find everything related to testing and how to add your own test suite [here](/src/tests/README.md)

## Developing new tools

1. Place code in appropriate directory or create new ones. E.g. sphinx-extensions inside `extensions`
2. Create a dedicated test directory
3. Include an appropriate README in markdown

> If you want to develop your own Sphinx extension, check out the [extensions guide](/docs/internals/extensions/extension_guide.md)

## Updating dependencies

The file [requirements.in](./requirements.in) is a [PIP requirements file](https://pip.pypa.io/en/stable/reference/requirements-file-format/) that describes the first level dependencies of a docs build.

The files [requirements.txt](./requirements.txt) and
[requirements_py314.txt](./requirements_py314.txt) are [pip-compile lock
files](https://pip-tools.readthedocs.io/en/latest/cli/pip-compile/) for Python
3.12 and Python 3.14 respectively. Both hold the pinned dependency tree
calculated from [requirements.in](./requirements.in).

To update dependencies (e.g. after adding a dependency), run:
```
bazel run //src:requirements.update
```

Update the Python 3.14 dependency lock with its matching toolchain:

```bash
bazel run --@rules_python//python/config_settings:python_version=3.14 //src:requirements_py314.update
```

To update the full dependency tree, run
```
bazel run //src:requirements.update -- --upgrade
```

To upgrade the Python 3.14 dependency tree, run:

```bash
bazel run --@rules_python//python/config_settings:python_version=3.14 //src:requirements_py314.update -- --upgrade
```

### Dev dependencies

The file [requirements_dev.in](./requirements_dev.in) holds the packages for
tests and the IDE venv (`ide_support`): pytest, pyfakefs and basedpyright.
Docs targets do not get these packages.

The files [requirements_dev.txt](./requirements_dev.txt) and
[requirements_dev_py314.txt](./requirements_dev_py314.txt) are its lock files.
They feed the pip hub `docs_as_code_dev_hub_env`.
Each one uses the docs lock of the same Python version as constraint.
So regenerate them after each change to a docs lock:

```bash
bazel run //src:requirements_dev.update
bazel run --@rules_python//python/config_settings:python_version=3.14 //src:requirements_dev_py314.update
```

## Best Practices

1. **Documentation**
   - Keep READMEs up-to-date
   - Document architectural decisions in `docs/internals/decisions/`
   - Include examples in extension documentation

2. **Testing**
   - Write tests for all new functionality
   - Use appropriate test sizes (small/medium/large)
   - Include both positive and negative test cases

3. **Code Organization**
   - Follow existing directory structure
   - Keep extensions modular and focused
   - Use consistent naming conventions

## Troubleshooting

Common issues and solutions:

1. **Bazel Build Failures**
   - Check Bazel version compatibility
   - Verify Python environment
   - Review recent changes to BUILD files

2. **Documentation Build Issues**
   - Validate Sphinx configuration
   - Check for RST syntax errors
   - Verify extension dependencies

## Additional Resources
- [Sphinx extension guide](/docs/internals/extensions/extension_guide.md)
- [S-CORE Metamodel Documentation](/docs/internals/extensions/metamodel.md)
- [Pytest Integration Guide](/score_pytest/README.md)
