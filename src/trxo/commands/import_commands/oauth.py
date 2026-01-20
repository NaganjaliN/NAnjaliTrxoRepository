"""
OAuth import commands.

This module provides import functionality for ForgeRock OAuth2 clients with script dependencies.
"""

import json
from typing import List, Dict, Any
import typer
from trxo.utils.console import error, info, warning
from .base_importer import BaseImporter
from .scripts import ScriptImporter


class OAuthImporter(BaseImporter):
    """Enhanced importer for ForgeRock OAuth2 Clients with script dependencies"""

    def __init__(self, realm: str = "alpha"):
        super().__init__()
        self.realm = realm
        self.script_importer = ScriptImporter(realm=realm)

    def get_required_fields(self) -> List[str]:
        return ["_id"]

    def get_item_type(self) -> str:
        return "OAuth2_Clients"

    def get_api_endpoint(self, item_id: str, base_url: str) -> str:
        return self._construct_api_url(base_url, f"/am/json/realms/root/realms/{self.realm}/realm-config/agents/OAuth2Client/{item_id}")

    def load_data_from_file(self, file_path: str) -> List[Dict[str, Any]]:
        """Override to handle OAuth structure with clients and scripts sections"""
        import os
        import json

        # Convert to absolute path if relative
        if not os.path.isabs(file_path):
            file_path = os.path.abspath(file_path)

        # Check if file exists
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        # Read and parse JSON file
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        # If we have filtered clients from cherry-pick, return those
        if hasattr(self, '_filtered_clients'):
            return self._filtered_clients

        # Check if this is the new standard structure with metadata and data sections
        if isinstance(data, dict) and "data" in data:
            data_section = data["data"]
            # Check if data section has clients and scripts (OAuth export format)
            if isinstance(data_section, dict) and "clients" in data_section and "scripts" in data_section:
                # Store the full data for later use in import_from_file
                self._oauth_export_data = data_section
                # Return clients for the base importer to process
                return data_section["clients"]
            else:
                # Standard structure but not OAuth format - use parent method
                return super().load_data_from_file(file_path)
        # Check if this is the legacy structure with direct clients and scripts
        elif isinstance(data, dict) and "clients" in data and "scripts" in data:
            # Store the full data for later use in import_from_file
            self._oauth_export_data = data
            # Return clients for the base importer to process
            return data["clients"]
        else:
            # Use the parent method for other legacy structures
            return super().load_data_from_file(file_path)

    def validate_import_hash(self, items_to_process: List[Dict[str, Any]], force: bool = False) -> bool:
        """Override to validate hash using complete OAuth data structure (clients + scripts)"""
        if force:
            from trxo.utils.console import warning
            warning("⚠️  Force import enabled - skipping hash validation")
            return True

        # If we have OAuth export data, use the complete structure for hash validation
        if hasattr(self, '_oauth_export_data'):
            from trxo.utils.console import info
            info("Using complete OAuth data structure for hash validation")
            return self.hash_manager.validate_import_hash(self._oauth_export_data, "oauth", force)
        else:
            # Fall back to standard validation for legacy formats
            return super().validate_import_hash(items_to_process, force)

    def import_from_file(self, file_path: str = None, **kwargs):
        """Override to handle OAuth structure with clients and scripts sections"""
        try:
            # Load and parse the JSON file - this will set _oauth_export_data if new structure
            clients_data = self.load_data_from_file(file_path)

            # Check if we have the OAuth export structure
            if hasattr(self, '_oauth_export_data'):
                oauth_data = self._oauth_export_data
                info("Detected OAuth export format with clients and scripts sections")

                # First import scripts (dependencies) - no cherry-pick for scripts
                scripts_data = oauth_data.get("scripts", [])
                if scripts_data:
                    info(f"Importing {len(scripts_data)} script dependencies first...")
                    self._import_scripts(scripts_data, **kwargs)

                # Apply cherry-pick filtering to clients if specified
                cherry_pick = kwargs.get('cherry_pick')
                if cherry_pick:
                    info(f"Applying cherry-pick filter for OAuth clients: {cherry_pick}")
                    clients_data = self._apply_cherry_pick_filter(clients_data, cherry_pick)
                    if not clients_data:
                        warning("No OAuth clients found matching cherry-pick criteria")
                        return

                # Import OAuth clients - use the original file for hash validation
                info(f"Importing {len(clients_data)} OAuth clients...")

                # Temporarily store filtered clients and call parent method
                self._filtered_clients = clients_data
                super().import_from_file(file_path=file_path, **kwargs)

                # Clean up
                if hasattr(self, '_filtered_clients'):
                    delattr(self, '_filtered_clients')
                delattr(self, '_oauth_export_data')
            else:
                # Fallback to legacy format - use parent method
                info("Using legacy OAuth import format")
                super().import_from_file(file_path=file_path, **kwargs)

        except Exception as e:
            error(f"OAuth import failed: {str(e)}")
            raise

    def _import_scripts(self, scripts_data: List[Dict[str, Any]], **kwargs):
        """Import script dependencies as part of OAuth import"""
        if not scripts_data:
            return

        info("Importing script dependencies...")

        # Import scripts directly using the script importer's update logic
        try:
            # Get authentication details from kwargs
            token, base_url = self.script_importer.initialize_auth(
                jwk_path=kwargs.get('jwk_path'),
                client_id=kwargs.get('client_id'),
                sa_id=kwargs.get('sa_id'),
                base_url=kwargs.get('base_url'),
                project_name=kwargs.get('project_name'),
                auth_mode=kwargs.get('auth_mode'),
                onprem_username=kwargs.get('onprem_username'),
                onprem_password=kwargs.get('onprem_password'),
                onprem_realm=kwargs.get('onprem_realm')
            )

            # Process each script directly
            for script in scripts_data:
                script_id = script.get("_id")
                if script_id:
                    try:
                        success = self.script_importer.update_item(script, token, base_url)
                        if success:
                            info(f"Successfully imported script dependency: {script_id}")
                        else:
                            warning(f"Failed to import script dependency: {script_id}")
                    except Exception as e:
                        warning(f"Error importing script {script_id}: {str(e)}")
                else:
                    warning("Script missing _id field, skipping")

        except Exception as e:
            warning(f"Script import failed: {str(e)}")

    def update_item(self, item_data: Dict[str, Any], token: str, base_url: str) -> bool:
        """Update a single OAuth2 Client via API"""
        item_id = item_data.get("_id")

        if not item_id:
            error(f"OAuth2 Client '{item_id}' missing _id field, skipping")
            return False

        # Construct URL with OAuth2 Client ID
        url = self.get_api_endpoint(item_id, base_url)

        # Prepare payload by excluding _id and _rev fields
        filtered_data = {k: v for k, v in item_data.items() if k not in ["_id", "_rev"]}
        payload = json.dumps(filtered_data)

        headers = {
            "Content-Type": "application/json",
            "Accept-API-Version": "resource=1.0",
        }
        headers = {**headers, **self.build_auth_headers(token)}

        try:
            self.make_http_request(url, "PUT", headers, payload)
            info(f"Successfully updated OAuth2 Client: (ID: {item_id})")
            return True

        except Exception as e:
            error(f"Error updating OAuth2 Client '{item_id}': {str(e)}")
            return False

    def delete_item(self, item_id: str, token: str, base_url: str) -> bool:
        """Delete a single OAuth2 Client via API"""
        url = self.get_api_endpoint(item_id, base_url)

        headers = {
            "Accept-API-Version": "resource=1.0",
        }
        headers = {**headers, **self.build_auth_headers(token)}

        try:
            self.make_http_request(url, "DELETE", headers)
            info(f"Successfully deleted OAuth2 Client: {item_id}")
            return True
        except Exception as e:
            error(f"Error deleting OAuth2 Client '{item_id}': {str(e)}")
            return False


def create_oauth_import_command():
    """Create the OAuth import command function"""
    def import_oauth(
        realm: str = typer.Option("alpha", "--realm", help="Target realm name (default: alpha)"),
        cherry_pick: str = typer.Option(None, "--cherry-pick", help="Import only specific OAuth2 clients with these IDs(_id) (comma-separated for multiple IDs, e.g., id1,id2,id3)"),
        sync: bool = typer.Option(False, "--sync", help="Sync mode: delete items not in source (mirror source to destination)"),
        diff: bool = typer.Option(False, "--diff", help="Show differences before import"),
        file: str = typer.Option(
            None, "--file", help="Path to JSON file containing OAuth2 Clients data"
        ),
        force_import: bool = typer.Option(False, "--force-import", "-f", help="Skip hash validation and force import"),
        rollback: bool = typer.Option(False, "--rollback", help="Automatically rollback imported items on first failure (requires git storage)"),
        branch: str = typer.Option(None, "--branch", help="Git branch to import from (Git mode only)"),
        jwk_path: str = typer.Option(
            None, "--jwk-path", help="Path to JWK private key file"
        ),
        client_id: str = typer.Option(None, "--client-id", help="Client ID"),
        sa_id: str = typer.Option(None, "--sa-id", help="Service Account ID"),
        base_url: str = typer.Option(
            None, "--base-url", help="Base URL for ForgeRock instance"
        ),
        project_name: str = typer.Option(
            None, "--project-name", help="Project name for argument mode (optional)"
        ),
        auth_mode: str = typer.Option(None, "--auth-mode", help="Auth mode override: service-account|onprem"),
        onprem_username: str = typer.Option(None, "--onprem-username", help="On-Prem username"),
        onprem_password: str = typer.Option(None, "--onprem-password", help="On-Prem password", hide_input=True),
        onprem_realm: str = typer.Option("root", "--onprem-realm", help="On-Prem realm"),
    ):
        """Import OAuth2 Clients configuration with script dependencies from JSON file (local mode) or Git repository (Git mode)"""
        importer = OAuthImporter(realm=realm)
        importer.import_from_file(
            file_path=file,
            realm=realm,
            jwk_path=jwk_path,
            client_id=client_id,
            sa_id=sa_id,
            base_url=base_url,
            project_name=project_name,
            auth_mode=auth_mode,
            onprem_username=onprem_username,
            onprem_password=onprem_password,
            onprem_realm=onprem_realm,
            force_import=force_import,
            branch=branch,
            diff=diff,
            rollback=rollback,
            sync=sync,
            cherry_pick=cherry_pick,
        )

    return import_oauth
