"""
Base importer class for import commands.

This module provides the base class for all import operations with
common functionality like file loading, API calls, and progress tracking.
"""

import json
from abc import abstractmethod
from typing import Optional, List, Dict, Any
from pathlib import Path
import typer
from trxo.utils.console import success, error, info, warning
from trxo.utils.hash_manager import HashManager, get_command_name_from_item_type
from trxo.utils.git_manager import setup_git_for_import, GitManager
from ..shared.base_command import BaseCommand


class BaseImporter(BaseCommand):
    """Base class for all import operations"""

    def __init__(self):
        super().__init__()
        self.hash_manager = HashManager(self.config_store)
        self._git_manager = None

    def import_from_file(
        self,
        file_path: Optional[str] = None,
        realm: Optional[str] = None,
        jwk_path: Optional[str] = None,
        client_id: Optional[str] = None,
        sa_id: Optional[str] = None,
        base_url: Optional[str] = None,
        project_name: Optional[str] = None,
        auth_mode: Optional[str] = None,
        onprem_username: Optional[str] = None,
        onprem_password: Optional[str] = None,
        onprem_realm: Optional[str] = None,
        force_import: bool = False,
        branch: Optional[str] = None,
        diff: bool = False,
        rollback: bool = False,
        sync: bool = False,
        cherry_pick: Optional[str] = None,
    ) -> None:
        """Main import workflow with Git and local storage support

        Args:
            file_path: Path to file (local mode)
            realm: Realm to import to
            jwk_path: Path to JWK file
            client_id: Client ID for authentication
            sa_id: Service account ID
            base_url: Base URL for API
            project_name: Project name
            auth_mode: Authentication mode
            onprem_username: On-premise username
            onprem_password: On-premise password
            onprem_realm: On-premise realm
            force_import: Force import without confirmation
            branch: Git branch to import from (git mode)
            diff: Show differences before import (no actual import)
            rollback: Automatically rollback on failure
            sync: Sync mode - delete items not in source (mirror source to destination)
            cherry_pick: ID of specific item to import (cherry-pick mode)
        """
        try:
            # Initialize authentication
            token, api_base_url = self.initialize_auth(
                jwk_path=jwk_path,
                client_id=client_id,
                sa_id=sa_id,
                base_url=base_url,
                project_name=project_name,
                auth_mode=auth_mode,
                onprem_username=onprem_username,
                onprem_password=onprem_password,
                onprem_realm=onprem_realm,
            )

            # Handle diff mode - show differences and exit
            if diff:
                self._perform_diff_analysis(
                    file_path=file_path,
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
                    branch=branch,
                )
                return

            # Determine storage mode and load data
            storage_mode = self._get_storage_mode()
            item_type = self.get_item_type()

            if storage_mode == "git":
                items_to_process = self._import_from_git(realm, force_import, branch)
                # print("\n\nItems to process: ", len(items_to_process))
            else:
                if not file_path:
                    error("File path is required for local storage mode")
                    raise typer.Exit(1)
                items_to_process = self._import_from_local(file_path, force_import)

            if not items_to_process:
                warning("No items found to import")
                return

            # Apply cherry-pick filtering if specified
            if cherry_pick:
                # Validate cherry-pick argument - check if it looks like a filename or other option
                if cherry_pick.endswith('.json') or cherry_pick.startswith('--') or cherry_pick in ['alpha', 'bravo', 'charlie']:
                    error(f"Invalid cherry-pick ID: '{cherry_pick}'. Please provide a valid item ID.")
                    error("Usage: --cherry-pick <id1> or --cherry-pick <id1,id2,id3>")
                    raise typer.Exit(1)

                items_to_process = self._apply_cherry_pick_filter(items_to_process, cherry_pick)
                if not items_to_process:
                    # Parse IDs for better error message
                    cherry_pick_ids = [id.strip() for id in cherry_pick.split(',') if id.strip()]
                    if len(cherry_pick_ids) == 1:
                        warning(f"No items found with ID '{cherry_pick_ids[0]}' for cherry-pick import")
                    else:
                        warning(f"No items found with IDs {cherry_pick_ids} for cherry-pick import")
                    return
  
            success(f"Loaded {len(items_to_process)} {item_type} for import")

            # If rollback requested, create a baseline snapshot first
            rollback_manager = None
            if rollback:
                try:
                    from trxo.utils.rollback_manager import RollbackManager
                    rollback_manager = RollbackManager(self.get_item_type(), realm)

                    # Provide GitManager if in git mode so snapshot is persisted
                    git_mgr = None
                    if storage_mode == "git":
                        git_mgr = self._setup_git_manager(branch)

                    created = rollback_manager.create_baseline_snapshot(token, api_base_url, git_mgr)
                    if not created:
                        warning("Could not create baseline snapshot - rollback will be unavailable if import fails")
                except Exception as e:
                    warning(f"Failed to initialize rollback manager: {e}")

            # Process items (track for rollback if requested)
            self.process_items(items_to_process, token, api_base_url, rollback_manager=rollback_manager, rollback_on_failure=rollback)

            # Handle sync deletions if sync mode enabled
            if sync:
                self._handle_sync_deletions(
                    token=token,
                    base_url=api_base_url,
                    file_path=file_path,
                    realm=realm,
                    jwk_path=jwk_path,
                    client_id=client_id,
                    sa_id=sa_id,
                    project_name=project_name,
                    auth_mode=auth_mode,
                    onprem_username=onprem_username,
                    onprem_password=onprem_password,
                    onprem_realm=onprem_realm,
                    branch=branch,
                    force=force_import,
                )

            # Print summary
            self.print_summary()

        finally:
            # Clean up resources
            self.cleanup()

    def process_items(
        self, items: List[Dict[str, Any]], token: str, base_url: str
        , rollback_manager: Optional[object] = None, rollback_on_failure: bool = False
    ) -> None:
        """Process all items and track success/failure"""
        item_type = self.get_item_type()
        info(f"Processing {len(items)} {item_type}...")

        self.successful_updates = 0
        self.failed_updates = 0

        for item in items:
            # Determine item identifier
            item_id = None
            if isinstance(item, dict):
                item_id = item.get("_id") or item.get("id") or item.get("name")

            action = "updated"
            baseline_item = None
            if rollback_manager and item_id:
                baseline_item = rollback_manager.baseline_snapshot.get(str(item_id))
                action = "updated" if baseline_item else "created"

            try:
                if self.update_item(item, token, base_url):
                    self.successful_updates += 1
                    # Track for rollback
                    if rollback_manager and item_id:
                        rollback_manager.track_import(str(item_id), action, baseline_item)
                else:
                    self.failed_updates += 1
                    # On failure, if rollback requested, execute rollback ONCE and exit
                    if rollback_on_failure and rollback_manager:
                        info(f"\nImport failed on item {item_id or '<unknown>'} - executing rollback")
                        report = rollback_manager.execute_rollback(token, base_url)
                        # Print rollback summary
                        self._print_rollback_report(report)
                        raise typer.Exit(1)
                    # otherwise continue
            except typer.Exit:
                # Re-raise Exit exceptions without catching them
                raise
            except Exception as e:
                self.failed_updates += 1
                if rollback_on_failure and rollback_manager:
                    info(f"Exception during import of {item_id or '<unknown>'}: {e} - executing rollback")
                    report = rollback_manager.execute_rollback(token, base_url)
                    # Print rollback summary
                    self._print_rollback_report(report)
                    raise typer.Exit(1)
    
    def _get_storage_mode(self) -> str:
        """Get storage mode from project configuration"""
        try:
            current_project = self.config_store.get_current_project()
            if current_project:
                project_config = self.config_store.get_project_config(current_project)
                return project_config.get("storage_mode", "local")
            return "local"
        except Exception:
            return "local"

    def _setup_git_manager(self, branch: str = None) -> GitManager:
        """Setup Git manager for Git operations

        Args:
            branch: Optional branch name to import from
        """
        if self._git_manager is None:
            try:
                git_credentials = self.config_store.get_git_credentials()
                if not git_credentials or not all(git_credentials.values()):
                    error("Git credentials not found. Please run 'trxo config' to set up Git integration.")
                    raise typer.Exit(1)

                username, repo_url, token = git_credentials.values()
                self._git_manager = setup_git_for_import(username, token, repo_url, branch)
            except Exception as e:
                error(f"Failed to setup Git manager: {e}")
                raise typer.Exit(1)
        return self._git_manager

    def _import_from_local(self, file_path: str, force_import: bool) -> List[Dict[str, Any]]:
        """Import from local file with hash validation"""
        item_type = self.get_item_type()
        info(f"Loading {item_type} from local file: {file_path}")

        try:
            items_to_process = self.load_data_from_file(file_path)

            # Generate hash for import data and validate against stored export hash
            if not self.validate_import_hash(items_to_process, force_import):
                error("Import validation failed: Hash mismatch with exported data")
                raise typer.Exit(1)

            return items_to_process
        except Exception as e:
            error(f"Failed to load {item_type} from local file: {str(e)}")
            raise typer.Exit(1)

    def _import_from_git(self, realm: Optional[str], force_import: bool, branch: Optional[str] = None) -> List[Dict[str, Any]]:
        """Import from Git repository with intelligent file discovery

        Args:
            realm: Realm to import to
            force_import: Force import without confirmation
            branch: Git branch to import from
        """
        item_type = self.get_item_type()

        # Determine effective realm based on component type
        root_level_components = [
            "custom endpoints", "email templates", "managed_objects", "sync mappings",
            "IDM connectors", "Privileges", "Applications", "Environment_Secrets",
            "Environment_Variables", "Realms"
        ]

        if item_type in root_level_components:
            # Root-level configs always use 'root' realm
            effective_realm = "root"
            if branch:
                info(f"Loading {item_type} from Git repository (root level, branch: {branch})...")
            else:
                info(f"Loading {item_type} from Git repository (root level)...")
        else:
            # Realm-specific configs default to 'alpha' if not specified
            effective_realm = realm if realm is not None else "alpha"
            if branch:
                info(f"Loading {item_type} from Git repository (realm: {effective_realm}, branch: {branch})...")
            else:
                info(f"Loading {item_type} from Git repository (realm: {effective_realm})...")

        # Setup Git manager with optional branch
        git_manager = self._setup_git_manager(branch)
        repo_path = Path(git_manager.local_path)

        # Display current branch information
        try:
            current_branch = git_manager.get_current_branch()
            info(f"🌿 Using branch: {current_branch}")
        except Exception:
            pass

        # Discover files in Git repository
        discovered_files = self._discover_git_files(repo_path, item_type, effective_realm)

        if not discovered_files:
            if item_type in root_level_components:
                error(f"No {item_type} files found in Git repository (root level)")
            else:
                error(f"No {item_type} files found for realm '{effective_realm}' in Git repository")
                if realm is None:
                    error("Defaulted to 'alpha' realm. Use --realm to specify a different realm")
            raise typer.Exit(1)

        # Load and combine data from discovered files
        all_items = []
        for file_path in discovered_files:
            try:
                info(f"Loading from: {file_path.relative_to(repo_path)}")
                items = self._load_git_file(file_path)

                all_items.extend(items)
            except Exception as e:
                warning(f"Failed to load {file_path.name}: {e}")
                continue

        if not all_items:
            error(f"No valid {item_type} data found in discovered files")
            raise typer.Exit(1)

        # For Git mode, skip hash validation (Git provides integrity)
        if not force_import:
            info("Git mode: Skipping hash validation (Git provides data integrity)")

        return all_items

    def validate_import_hash(self, items_to_process: List[Dict[str, Any]], force: bool = False) -> bool:
        """Validate import data hash against stored export hash"""
        # Get command name for hash lookup
        command_name = get_command_name_from_item_type(self.get_item_type())

        # Use HashManager for validation
        return self.hash_manager.validate_import_hash(items_to_process, command_name, force)

    def _discover_git_files(self, repo_path: Path, item_type: str, realm: Optional[str]) -> List[Path]:
        """Discover files in Git repository based on item type and realm"""
        discovered_files = []

        # Component mapping (maps item_type to directory name)
        component_map = {
            # Direct mappings
            "journeys": "journeys",
            "scripts": "scripts",
            "themes": "themes",
            "services": "services",
            "policies": "policies",
            "oauth": "oauth",
            "saml": "saml",
            "agents_web": "agents_web",
            "agents_gateway": "agents_gateway",
            "agents_java": "agents_java",
            "authn": "authn",
            "email_templates": "email_templates",
            "endpoints": "endpoints",
            "esv_secrets": "esv",
            "esv_variables": "esv",
            "managed": "managed",
            "mappings": "mappings",
            "connectors": "connectors",
            "applications": "applications",
            "webhooks": "webhooks",
            "privileges": "privileges",
            "realms": "realms",
            # Descriptive name mappings (from get_item_type())
            "authentication settings": "authn",
            "Applications": "applications",
            "Journeys": "journeys",
            "Scripts": "scripts",
            "Themes": "themes",
            "themes (ui/themerealm)": "themes",
            "Services": "services",
            "Policies": "policies",
            "OAuth": "oauth",
            "OAuth2_Clients": "oauth",
            "SAML": "saml",
            "saml": "saml",
            "Web Agents": "agents_web",
            "Gateway Agents": "agents_gateway",
            "Java Agents": "agents_java",
            "IdentityGatewayAgent agents": "agents_gateway",
            "J2EEAgent agents": "agents_java",
            "WebAgent agents": "agents_web",
            "Email Templates": "email_templates",
            "email templates": "email_templates",
            "Endpoints": "endpoints",
            "custom endpoints": "endpoints",
            # "ESV Secrets": "esv_secrets",
            # "ESV Variables": "esv_variables",
            "Environment_Secrets": "esv_secrets",
            "Environment_Variables": "esv_variables",
            "Managed Objects": "managed",
            "managed_objects": "managed",
            "Mappings": "mappings",
            "sync mappings": "mappings",
            "Connectors": "connectors",
            "IDM connectors": "connectors",
            "Webhooks": "webhooks",
            "webhooks": "webhooks",
            "Privileges": "privileges",
            "Realms": "realms"
        }

        component = component_map.get(item_type, item_type)

        # Handle dynamic patterns like "policies (realm)"
        if component == item_type and "(" in item_type:
            base_type = item_type.split("(")[0].strip()
            component = component_map.get(base_type, base_type)

        if realm:
            # Search in specific realm
            realm_component_dir = repo_path / realm / component
            if realm_component_dir.exists():
                for json_file in realm_component_dir.glob("*.json"):
                    discovered_files.append(json_file)
                    info(f"Found: {json_file.relative_to(repo_path)}")
        else:
            # Search in all realms
            for realm_dir in repo_path.iterdir():
                if realm_dir.is_dir() and not realm_dir.name.startswith('.'):
                    component_dir = realm_dir / component
                    if component_dir.exists():
                        for json_file in component_dir.glob("*.json"):
                            discovered_files.append(json_file)
                            info(f"Found: {json_file.relative_to(repo_path)}")

        return discovered_files

    def _load_git_file(self, file_path: Path) -> List[Dict[str, Any]]:
        """Load and parse a JSON file from Git repository"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # Handle Git export format with metadata structure
            if isinstance(data, dict):
                if "data" in data:
                    # Git export format: {"metadata": {...}, "data": {"result": [...]}}
                    data_section = data["data"]
                    if isinstance(data_section, dict) and "result" in data_section:
                        # Extract the result array
                        result = data_section["result"]
                        return result if isinstance(result, list) else [result]
                    elif isinstance(data_section, list):
                        # Direct list in data section
                        return data_section
                    else:
                        # Single item in data section
                        return [data_section]
                else:
                    # Direct data format (backward compatibility)
                    return [data]
            elif isinstance(data, list):
                # Direct list format
                return data
            else:
                warning(f"Unexpected data format in {file_path.name}")
                return []

        except json.JSONDecodeError as e:
            error(f"Invalid JSON in {file_path.name}: {e}")
            return []
        except Exception as e:
            error(f"Failed to read {file_path.name}: {e}")
            return []

    def _get_command_name_for_diff(self) -> str:
        """Get the command name for data fetcher based on item type"""
        item_type = self.get_item_type()
        # Normalize item_type by removing any trailing parenthesized context like " (alpha)" or " (bravo)"
        import re
        base_type = re.sub(r"\s*\(.*\)$", "", item_type).strip()

        # Map item types to command names for data fetcher
        type_to_command = {
            # Agent types
            "IdentityGatewayAgent agents": "agents_gateway",
            "J2EEAgent agents": "agents_java",
            "WebAgent agents": "agents_web",

            # Standard types
            "Applications": "applications",
            "authentication settings": "authn",
            "IDM connectors": "connectors",
            "email templates": "email",
            "custom endpoints": "endpoints",
            "Environment_Secrets": "esv_secrets",
            "Environment_Variables": "esv_variables",
            "journeys": "journeys",
            "managed_objects": "managed",
            "sync mappings": "mappings",
            "OAuth2_Clients": "oauth",
            "policies (alpha)": "policies",
            "policies": "policies",
            "Privileges": "privileges",
            "realms": "realms",
            "saml": "saml",
            "scripts": "scripts",
            "services": "services",
            "themes (ui/themerealm)": "themes",
            "themes": "themes",
            "webhooks (alpha)": "webhooks",
            "webhooks": "webhooks",
        }

        # Try normalized lookup first, then original, then fallback to a safe snake_case
        if base_type in type_to_command:
            return type_to_command[base_type]

        if item_type in type_to_command:
            return type_to_command[item_type]

        # Fallback: return a safe snake_case version of the base type
        return base_type.lower().replace(" ", "_")

    def _perform_diff_analysis(
        self,
        file_path: Optional[str] = None,
        realm: Optional[str] = None,
        jwk_path: Optional[str] = None,
        client_id: Optional[str] = None,
        sa_id: Optional[str] = None,
        base_url: Optional[str] = None,
        project_name: Optional[str] = None,
        auth_mode: Optional[str] = None,
        onprem_username: Optional[str] = None,
        onprem_password: Optional[str] = None,
        onprem_realm: Optional[str] = None,
        branch: Optional[str] = None,
    ) -> None:
        """Perform diff analysis and display results"""
        try:
            from trxo.utils.diff_manager import DiffManager

            # info("🔍 Performing diff analysis...")

            # Get command name for data fetcher
            command_name = self._get_command_name_for_diff()

            # Create diff manager and perform analysis
            diff_manager = DiffManager()
            diff_result = diff_manager.perform_diff(
                command_name=command_name,
                file_path=file_path,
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
                branch=branch,
                generate_html=True,
            )

            if diff_result:
                # Show summary of what would happen
                total_changes = (
                    len(diff_result.added_items) +
                    len(diff_result.modified_items) +
                    len(diff_result.removed_items)
                )

                if total_changes > 0:
                    warning(f"Import would make {total_changes} changes")
                    info("Use the import command without --diff to proceed with the import")
                else:
                    success("No changes would be made - data is already up to date")
            else:
                error("Diff analysis failed")

        except ImportError:
            error("Diff functionality requires deepdiff. Install with: pip install deepdiff>=6.0.0")
        except Exception as e:
            error(f"Diff analysis failed: {str(e)}")

    def _print_rollback_report(self, report: Dict[str, Any]) -> None:
        """Print a formatted rollback report"""
        from trxo.utils.console import warning as console_warning
        
        # console_warning("\n" + "="*60)
        # console_warning("ROLLBACK REPORT")
        # console_warning("="*60)
        
        # print("\n" + "="*60)
        # print("\t\t\tROLLBACK REPORT")
        # print("="*60)
        # Print rolled back items
        rolled_back = report.get("rolled_back", [])
        # print("The length of rolled back items is: ", len(rolled_back))
        if len(rolled_back) >= 1:
            print("\n" + "="*60)
            print("\t\t\tROLLBACK REPORT")
            print("="*60)
            info(f"✓ Successfully rolled back {len(rolled_back)} item(s):")
            for item in rolled_back:
                if "action" in item and "id" not in item:
                    # Managed config restore
                    info(f"  • {item['action']}")
                else:
                    item_id = item.get("id", "unknown")
                    action = item.get("action", "unknown")
                    info(f"  • {item_id} ({action})")
        else:
            print("\nNo Items were rolled back, as the first item was failed.")
        
        # Print errors
        errors = report.get("errors", [])
        if errors:
            console_warning(f"✗ Failed to roll back {len(errors)} item(s):")
            for error_item in errors:
                item_id = error_item.get("id", "unknown")
                error_msg = error_item.get("error", "unknown error")
                console_warning(f"  • {item_id}: {error_msg}")
        
        # console_warning("="*60 + "\n")
        print("="*60 + "\n")

    def _apply_cherry_pick_filter(self, items: List[Dict[str, Any]], cherry_pick_ids: str) -> List[Dict[str, Any]]:
        """Filter items to only include those with the specified IDs for cherry-pick import

        Args:
            items: List of items to filter
            cherry_pick_ids: Comma-separated IDs of items to cherry-pick

        Returns:
            List containing only the matching items, or empty list if none found
        """
        # Parse comma-separated IDs
        target_ids = [id.strip() for id in cherry_pick_ids.split(',') if id.strip()]

        if not target_ids:
            error("Cherry-pick: No valid IDs provided")
            return []

        filtered_items = []
        found_ids = []

        for target_id in target_ids:
            item_found = False

            for item in items:
                # Check for _id field first (primary identifier)
                item_id = item.get("_id")
                if item_id == "":
                    item_id = item.get("_type")["_id"]
                    # print(item_id)
                if item_id == target_id:
                    filtered_items.append(item)
                    found_ids.append(target_id)
                    info(f"Cherry-pick: Found item with _id '{target_id}'")
                    item_found = True
                    break

                # Fallback to other common ID fields if _id not found
                for id_field in ["id", "name"]:
                    if item.get(id_field) == target_id:
                        filtered_items.append(item)
                        found_ids.append(target_id)
                        info(f"Cherry-pick: Found item with {id_field} '{target_id}'")
                        item_found = True
                        break

                if item_found:  # Break inner loop if item found
                    break

        # Report any missing IDs
        missing_ids = [id for id in target_ids if id not in found_ids]
        if missing_ids:
            # available_ids = []
            # for item in items:
            #     item_id = item.get("_id") or item.get("id") or item.get("name", "unknown")
            #     available_ids.append(str(item_id))

            if len(missing_ids) == 1:
                error(f"Cherry-pick: Item with ID '{missing_ids[0]}' not found in export file")
            else:
                error(f"Cherry-pick: Items with IDs {missing_ids} not found in export file")

            # info(f"Available IDs: {', '.join(available_ids[:10])}" +
            #      (f" (and {len(available_ids) - 10} more)" if len(available_ids) > 10 else ""))

        return filtered_items

    @abstractmethod
    def get_api_endpoint(self, item_id: str, base_url: str) -> str:
        """Return the API endpoint for updating an item"""
        pass

    @abstractmethod
    def update_item(self, item_data: Dict[str, Any], token: str, base_url: str) -> bool:
        """Update a single item via API"""
        pass

    # @abstractmethod
    def delete_item(self, item_id: str, token: str, base_url: str) -> bool:
        """Delete a single item via API
        
        Default implementation - should be overridden by importers that support sync.
        
        Args:
            item_id: ID of item to delete
            token: Authentication token
            base_url: API base URL
            
        Returns:
            True if deletion successful, False otherwise
        """
        pass
        # error(f"Sync mode (--sync) is not yet implemented for {self.get_item_type()}")
        # error("This command does not support the --sync flag yet")
        # return False

    def _handle_sync_deletions(
        self,
        token: str,
        base_url: str,
        file_path: Optional[str] = None,
        realm: Optional[str] = None,
        jwk_path: Optional[str] = None,
        client_id: Optional[str] = None,
        sa_id: Optional[str] = None,
        project_name: Optional[str] = None,
        auth_mode: Optional[str] = None,
        onprem_username: Optional[str] = None,
        onprem_password: Optional[str] = None,
        onprem_realm: Optional[str] = None,
        branch: Optional[str] = None,
        force: bool = False,
    ) -> Optional[Dict[str, Any]]:
        """
        Handle deletion of orphaned items in sync mode
        
        Returns:
            Deletion summary or None if no deletions needed
        """
        from trxo.utils.diff_manager import DiffManager
        from trxo.utils.deletion_manager import DeletionManager
        
        info("\n🔄 Sync mode: Checking for orphaned items to delete...")
        
        # Get command name for diff
        command_name = self._get_command_name_for_diff()
        
        # Perform diff to identify removed items
        diff_manager = DiffManager()
        diff_result = diff_manager.perform_diff(
            command_name=command_name,
            file_path=file_path,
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
            branch=branch,
            generate_html=False,  # Don't generate HTML for sync operations
        )
        
        if not diff_result:
            warning("Could not perform diff analysis for sync mode")
            return None
        
        # Get items to delete
        deletion_manager = DeletionManager()
        items_to_delete = deletion_manager.get_items_to_delete(diff_result)
        
        if not items_to_delete:
            success("✓ No orphaned items found - nothing to delete")
            return None
        
        # Get user confirmation
        if not deletion_manager.confirm_deletions(items_to_delete, self.get_item_type(), force):
            warning("Deletion cancelled by user")
            raise typer.Exit(0)
        
        # Execute deletions
        info(f"\nDeleting {len(items_to_delete)} orphaned item(s)...")
        summary = deletion_manager.execute_deletions(
            items_to_delete=items_to_delete,
            delete_func=self.delete_item,
            token=token,
            base_url=base_url
        )
        
        # Print summary
        deletion_manager.print_summary(summary)
        
        return summary


class SimpleImporter(BaseImporter):
    """Simple importer for basic operations (like argument mode support)"""

    def get_required_fields(self) -> List[str]:
        return []

    def get_item_type(self) -> str:
        return "items"

    def get_api_endpoint(self, item_id: str, base_url: str) -> str:
        return f"{base_url}/dummy"

    def update_item(self, item_data: Dict[str, Any], token: str, base_url: str) -> bool:
        return True

    def delete_item(self, item_id: str, token: str, base_url: str) -> bool:
        return True
