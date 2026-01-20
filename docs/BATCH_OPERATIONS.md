# TRxO CLI - Batch Operations Guide

## Overview

The TRxO CLI now supports batch operations to export and import multiple configurations in a single command. This guide covers all available approaches and usage patterns.

## Approach 1: Batch Commands (Recommended)

### Installation

The batch commands are now integrated into your TRxO CLI. No additional setup required.

### Available Commands

```bash
trxo batch --help                    # Show batch command help
trxo batch export --help             # Show batch export help
trxo batch import --help             # Show batch import help
trxo batch generate-config --help    # Show config generator help
```

## Batch Export

### Basic Usage

```bash
# Export multiple configurations to a directory
trxo batch export realms services themes --dir batch_exports

# Export with authentication
trxo batch export realms services --dir exports \
  --auth-mode onprem \
  --base-url http://localhost:8080 \
  --onprem-username amAdmin \
  --onprem-password 'password'

# Export with scope/realm settings
trxo batch export services policies --scope realm --realm alpha --dir exports

# View multiple configurations in tables (no file export)
trxo batch export realms themes managed --view
```

### Advanced Options

```bash
# Continue on errors (default)
trxo batch export realms services themes --continue-on-error

# Stop on first error
trxo batch export realms services themes --stop-on-error

# Export all available configurations
trxo batch export realms services themes scripts saml journeys oauth users agents authn email_templates endpoints policies managed mappings connectors
```

## Batch Import

### Step 1: Generate Configuration Template

```bash
# Generate import config template
trxo batch generate-config --type import --output my_imports.json

# Generate with all available commands
trxo batch generate-config --type import --all --output full_imports.json

# Generate export config template
trxo batch generate-config --type export --output my_exports.json
```

### Step 2: Edit Configuration File

Edit the generated `my_imports.json`:

```json
{
  "description": "My batch import configuration",
  "imports": [
    {
      "command": "services",
      "file": "services_export.json",
      "scope": "global"
    },
    {
      "command": "policies",
      "file": "policies_export.json",
      "scope": "realm",
      "realm": "alpha"
    },
    {
      "command": "managed",
      "file": "managed_export.json"
    },
    {
      "command": "mappings",
      "file": "mappings_export.json"
    }
  ]
}
```

### Step 3: Run Batch Import

```bash
# Import using config file
trxo batch import my_imports.json

# Import with authentication
trxo batch import my_imports.json \
  --auth-mode service-account \
  --base-url https://tenant.example.com \
  --jwk-path /path/to/key.jwk \
  --client-id <client-id> \
  --sa-id <sa-id>

# Dry run (show what would be imported)
trxo batch import my_imports.json --dry-run

# Stop on first error
trxo batch import my_imports.json --stop-on-error
```

## Configuration File Formats

### Import Configuration

```json
{
  "description": "Batch import configuration",
  "imports": [
    {
      "command": "services",
      "file": "path/to/services.json",
      "scope": "global"
    },
    {
      "command": "policies",
      "file": "path/to/policies.json",
      "scope": "realm",
      "realm": "alpha"
    },
    {
      "command": "managed",
      "file": "path/to/managed.json"
    }
  ]
}
```

### Export Configuration (Future)

```json
{
  "description": "Batch export configuration",
  "exports": {
    "output_dir": "batch_exports",
    "commands": ["realms", "services", "themes", "managed"]
  }
}
```

## Available Commands

### Export Commands

- `realms` - Realm configurations
- `services` - AM services (global/realm)
- `themes` - UI themes
- `scripts` - Authentication scripts
- `saml` - SAML configurations
- `journeys` - Authentication journeys
- `oauth` - OAuth clients
- `agents` - Policy agents
- `authn` - Authentication settings
- `email_templates` - Email templates
- `endpoints` - Custom endpoints
- `policies` - Authorization policies
- `managed` - Managed objects
- `mappings` - Sync mappings
- `connectors` - IDM connectors

### Import Commands

- `realms` - Realm configurations
- `services` - AM services (global/realm)
- `themes` - UI themes
- `scripts` - Authentication scripts
- `saml` - SAML configurations
- `journeys` - Authentication journeys
- `oauth` - OAuth clients
- `agents` - Policy agents
- `authn` - Authentication settings
- `email_templates` - Email templates
- `endpoints` - Custom endpoints
- `policies` - Authorization policies
- `managed` - Managed objects
- `mappings` - Sync mappings
- `connectors` - IDM connectors

## Error Handling

### Continue on Error (Default)

```bash
trxo batch export realms services themes --continue-on-error
```

- Continues processing remaining commands if one fails
- Shows summary of successes and failures

### Stop on Error

```bash
trxo batch export realms services themes --stop-on-error
```

- Stops immediately when any command fails
- Useful for critical operations

## Authentication

All batch commands support the same authentication options as individual commands:

### Service Account Authentication

```bash
trxo batch export realms services \
  --auth-mode service-account \
  --base-url https://tenant.example.com \
  --jwk-path /path/to/key.jwk \
  --client-id <client-id> \
  --sa-id <sa-id>
```

### On-Premise Authentication

```bash
trxo batch import my_imports.json \
  --auth-mode onprem \
  --base-url http://localhost:8080 \
  --onprem-username amAdmin \
  --onprem-password 'password' \
  --onprem-realm root
```

## Best Practices

### 1. Use Configuration Files for Complex Imports

- Generate templates with `trxo batch generate-config`
- Version control your configuration files
- Use descriptive file names and paths

### 2. Test with Dry Run

```bash
trxo batch import my_imports.json --dry-run
```

### 3. Organize Output Directories

```bash
trxo batch export realms services themes --dir "exports/$(date +%Y%m%d)"
```

### 4. Handle Errors Appropriately

- Use `--continue-on-error` for bulk operations
- Use `--stop-on-error` for critical deployments

### 5. Use View Mode for Quick Inspection

```bash
trxo batch export realms services --view
```

## Migration Workflows

### Full Environment Export

```bash
# Export everything from source environment
trxo batch export realms services themes scripts saml journeys oauth users agents authn email_templates endpoints policies managed mappings connectors \
  --dir "migration/source_env" \
  --auth-mode onprem \
  --base-url http://source.example.com \
  --onprem-username amAdmin \
  --onprem-password 'password'
```

### Selective Import to Target

```bash
# Generate import config
trxo batch generate-config --type import --output migration_config.json

# Edit migration_config.json to specify files and settings

# Import to target environment
trxo batch import migration_config.json \
  --auth-mode service-account \
  --base-url https://target.example.com \
  --jwk-path /path/to/key.jwk \
  --client-id <client-id> \
  --sa-id <sa-id>
```

## Troubleshooting

### Common Issues

1. **File Not Found**

   - Check file paths in configuration
   - Use absolute paths if needed

2. **Authentication Failures**

   - Verify credentials and URLs
   - Check network connectivity

3. **Command Not Available**

   - Check available commands with `trxo batch export --help`
   - Some commands only support export or import

4. **Scope/Realm Issues**
   - Verify scope settings for services and policies
   - Check realm names and accessibility

### Debug Mode

```bash
# Add verbose output (if implemented)
trxo batch import my_imports.json --verbose

# Use dry run to test configuration
trxo batch import my_imports.json --dry-run
```

## Future Enhancements

### Planned Features

1. **Enhanced Individual Commands**

   ```bash
   trxo export services,themes,managed --dir exports
   trxo import services,policies --files services.json,policies.json
   ```

2. **Dependency Management**

   - Automatic ordering based on dependencies
   - Validation of required configurations

3. **Parallel Processing**

   - Concurrent exports/imports where safe
   - Progress bars and better status reporting

4. **Configuration Validation**
   - Pre-import validation
   - Compatibility checking between environments
