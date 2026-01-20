# TRxO Usage Guide

This guide explains how to use the TRxO CLI tool to manage your ForgeRock configurations across environments.

## Getting Started

### Project Setup

Before using TRxO, you need to create and configure a project:

1. **Create a new project:**

   ```bash
   trxo project create myproject
   ```

2. **Switch to your project:**

   ```bash
   trxo project switch myproject
   ```

3. **Configure authentication** (Interactive mode):

   ```bash
   trxo config setup
   ```

   You'll be prompted for:

   - JWK private key file path
   - Client ID
   - Service Account ID
   - Base URL for ForgeRock instance (token URL will be auto-generated)
   - Regions (optional)

4. **Authenticate and get token:**
   ```bash
   trxo login
   ```

### Managing Projects

- **List all projects:**

  ```bash
  trxo projects
  ```

- **Show current project configuration:**
  ```bash
  trxo config show
  ```

## Authentication Methods

TRxO supports multiple ways to provide credentials with the following priority:

**Priority Order:** Command Arguments > Config File > Interactive Prompt

### Method 1: Interactive Configuration (Recommended for Development)

```bash
trxo config setup
```

This will prompt you for all required credentials and save them to your project configuration.

### Method 2: Command Line Arguments (Recommended for CI/CD)

```bash
trxo config setup \
  --jwk-path /path/to/key.jwk \
  --client-id your-client-id \
  --sa-id your-service-account-id \
  --base-url https://your-instance.forgerock.io \
  --regions "US1"
```

### Method 3: Mixed Mode (Arguments + Interactive)

If you provide some arguments, TRxO will use them and only prompt for missing values:

```bash
trxo config setup --jwk-path /path/to/key.jwk --client-id myclient
# Will prompt for: Service Account ID, Base URL, etc.
```

### Method 4: Pipeline Authentication

For CI/CD pipelines, you can provide credentials directly to commands:

```bash
trxo login \
  --jwk-path /path/to/key.jwk \
  --client-id your-client-id \
  --sa-id your-service-account-id \
  --base-url https://your-instance.forgerock.io
```

## Current Available Commands

### Project Management

- `trxo project create <name>` - Create a new project
- `trxo project switch <name>` - Switch to a project
- `trxo projects` - List all projects

### Configuration Management

- `trxo config setup` - Configure authentication (interactive or with arguments)
- `trxo config show` - Show current project configuration

### Authentication

- `trxo login` - Authenticate and get access token (supports credential arguments)

### Getting Help

- Use `trxo --help` for general help
- Use `trxo <command> --help` for command-specific help
- Check your project configuration with `trxo config show`

## Examples

### Complete Setup Workflow

```bash
# 1. Create a project
trxo project create my-forgerock-project

# 2. Switch to the project
trxo project switch my-forgerock-project

# 3. Configure authentication
trxo config setup

# 4. Authenticate
trxo login

# 5. Verify setup
trxo config show
```
