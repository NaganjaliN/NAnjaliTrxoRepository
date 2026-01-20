# TRxO Installation Guide

This guide will help you install the TRxO CLI tool on your system.

## Prerequisites

Before installing TRxO, ensure you have the following:

- Python 3.8 or higher
- pip (Python package installer)
- A service account ID and JWK file for authentication
- A base URL for your ForgeRock instance

## Installation Methods

### Method 1: Install from Source

1. Clone the repository:

   ```bash
   git clone https://github.com/techcanopysl/ping-aic-config-tool.git
   cd ping-aic-config-tool
   ```

2. Install the package:
   ```bash
   pip install -e .
   ```

### Method 2: Install for Development

1. Clone the repository:

   ```bash
   git clone https://github.com/techcanopysl/ping-aic-config-tool.git
   cd ping-aic-config-tool
   ```

2. Create a virtual environment:

   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. Install in development mode:
   ```bash
   pip install -e ".[dev]"
   ```

## Verify Installation

To verify that TRxO is installed correctly, run:

```bash
pip show trxo
```

You should see the package information, including the version.

## Next Steps

After installation, proceed to the [Usage Guide](usage.md) to learn how to configure and use TRxO.
