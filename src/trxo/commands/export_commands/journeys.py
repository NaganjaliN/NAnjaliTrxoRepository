"""
Journeys export commands.

This module provides export functionality for ForgeRock journeys with full dependency resolution.
Exports journeys in Frodo v3+ format including nodes, scripts, email templates, themes, SAML entities, and social providers.
"""

import typer
from typing import Dict, Any, List, Set
from trxo.utils.console import info, warning
from .base_exporter import BaseExporter


class JourneysExporter(BaseExporter):
    """Custom exporter for journeys that includes all dependencies"""
    
    def __init__(self):
        super().__init__()
        self.realm = None
        self.api_base_url = None
        self.auth_headers = None
        
    def _fetch_node_recursive(
        self, 
        node_type: str, 
        node_id: str, 
        fetched_nodes: Dict[str, Any],
        visited: Set[str]
    ) -> None:
        """
        Recursively fetch a node and all its inner nodes.
        
        Args:
            node_type: Type of the node (e.g., 'PageNode', 'ScriptedDecisionNode')
            node_id: ID of the node
            fetched_nodes: Dictionary to store fetched nodes (keyed by ID)
            visited: Set of already visited node IDs to prevent infinite loops
        """
        # Skip if already fetched
        if node_id in visited:
            return
            
        visited.add(node_id)
        
        # Fetch the node
        node_url = f"{self.api_base_url}/am/json/realms/root/realms/{self.realm}/realm-config/authentication/authenticationtrees/nodes/{node_type}/{node_id}"
        
        try:
            response = self.make_http_request(node_url, "GET", self.auth_headers)
            node_data = response.json()
            
            # Store the node
            fetched_nodes[node_id] = node_data
            
            # Check for inner nodes (e.g., in PageNode, ContainerNode)
            # PageNode typically has a "nodes" array with objects like {"_id": "...", "nodeType": "..."}
            if "nodes" in node_data and isinstance(node_data["nodes"], list):
                for inner_node in node_data["nodes"]:
                    if isinstance(inner_node, dict) and "_id" in inner_node:
                        inner_node_id = inner_node["_id"]
                        inner_node_type = inner_node.get("nodeType", "")
                        if inner_node_type and inner_node_id:
                            self._fetch_node_recursive(inner_node_type, inner_node_id, fetched_nodes, visited)
                            
        except Exception as e:
            warning(f"Failed to fetch node {node_type}/{node_id}: {e}")
    
    def _fetch_all_tree_nodes(self, tree_config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Fetch all nodes for a tree, including recursive inner nodes.
        
        Args:
            tree_config: The tree configuration object
            
        Returns:
            Dictionary of all nodes keyed by node ID
        """
        fetched_nodes = {}
        visited = set()
        
        # Get entry node
        entry_node_id = tree_config.get("entryNodeId")
        if entry_node_id:
            # For entry node, we need to find its type from the tree.nodes list
            tree_nodes = tree_config.get("nodes", {})
            if isinstance(tree_nodes, dict):
                for node_id, node_info in tree_nodes.items():
                    if node_id == entry_node_id and isinstance(node_info, dict):
                        node_type = node_info.get("nodeType", "")
                        if node_type:
                            self._fetch_node_recursive(node_type, entry_node_id, fetched_nodes, visited)
        
        # Get all nodes from tree.nodes
        tree_nodes = tree_config.get("nodes", {})
        if isinstance(tree_nodes, dict):
            for node_id, node_info in tree_nodes.items():
                if isinstance(node_info, dict):
                    node_type = node_info.get("nodeType", "")
                    if node_type and node_id:
                        self._fetch_node_recursive(node_type, node_id, fetched_nodes, visited)
        
        return fetched_nodes
    
    def _identify_script_ids(self, nodes: Dict[str, Any]) -> Set[str]:
        """
        Scan nodes for script references.
        
        Args:
            nodes: Dictionary of node configurations
            
        Returns:
            Set of script IDs
        """
        script_ids = set()
        
        for node_id, node_data in nodes.items():
            if not isinstance(node_data, dict):
                continue
                
            # Look for "script" field (UUID)
            if "script" in node_data and isinstance(node_data["script"], str):
                script_ids.add(node_data["script"])
            
            # Some nodes might have scriptId instead
            if "scriptId" in node_data and isinstance(node_data["scriptId"], str):
                script_ids.add(node_data["scriptId"])
        
        return script_ids
    
    def _identify_email_template_ids(self, nodes: Dict[str, Any]) -> Set[str]:
        """
        Scan nodes for email template references.
        
        Args:
            nodes: Dictionary of node configurations
            
        Returns:
            Set of email template IDs/names
        """
        template_ids = set()
        
        for node_id, node_data in nodes.items():
            if not isinstance(node_data, dict):
                continue
                
            # Look for emailTemplateName or emailTemplateId
            if "emailTemplateName" in node_data and isinstance(node_data["emailTemplateName"], str):
                template_ids.add(node_data["emailTemplateName"])
            
            if "emailTemplateId" in node_data and isinstance(node_data["emailTemplateId"], str):
                template_ids.add(node_data["emailTemplateId"])
        
        return template_ids
    
    def _identify_theme_ids(self, nodes: Dict[str, Any]) -> Set[str]:
        """
        Scan nodes for theme references.
        
        Args:
            nodes: Dictionary of node configurations
            
        Returns:
            Set of theme IDs
        """
        theme_ids = set()
        
        for node_id, node_data in nodes.items():
            if not isinstance(node_data, dict):
                continue
                
            # Look for themeId
            if "themeId" in node_data and isinstance(node_data["themeId"], str):
                theme_ids.add(node_data["themeId"])
        
        return theme_ids
    
    def _identify_saml_entity_ids(self, nodes: Dict[str, Any]) -> Set[str]:
        """
        Scan nodes for SAML entity references.
        
        Args:
            nodes: Dictionary of node configurations
            
        Returns:
            Set of SAML entity IDs
        """
        entity_ids = set()
        
        for node_id, node_data in nodes.items():
            if not isinstance(node_data, dict):
                continue
                
            # Look for entityId
            if "entityId" in node_data and isinstance(node_data["entityId"], str):
                entity_ids.add(node_data["entityId"])
        
        return entity_ids
    
    def _identify_social_provider_ids(self, nodes: Dict[str, Any]) -> Set[str]:
        """
        Scan nodes for social identity provider references.
        
        Args:
            nodes: Dictionary of node configurations
            
        Returns:
            Set of social provider IDs
        """
        provider_ids = set()
        
        for node_id, node_data in nodes.items():
            if not isinstance(node_data, dict):
                continue
                
            # Look for provider or providerId
            if "provider" in node_data and isinstance(node_data["provider"], str):
                provider_ids.add(node_data["provider"])
            
            if "providerId" in node_data and isinstance(node_data["providerId"], str):
                provider_ids.add(node_data["providerId"])
        
        return provider_ids
    
    def _fetch_scripts(self, script_ids: Set[str]) -> Dict[str, Any]:
        """
        Fetch script definitions by ID.
        
        Args:
            script_ids: Set of script IDs to fetch
            
        Returns:
            Dictionary of scripts keyed by ID
        """
        scripts = {}
        
        for script_id in script_ids:
            # Try both endpoints
            urls = [
                f"{self.api_base_url}/am/json/realms/root/realms/{self.realm}/scripts/{script_id}",
                f"{self.api_base_url}/am/json/realms/root/realms/{self.realm}/realm-config/scripts/{script_id}"
            ]
            
            for url in urls:
                try:
                    response = self.make_http_request(url, "GET", self.auth_headers)
                    script_data = response.json()
                    scripts[script_id] = script_data
                    break  # Success, move to next script
                except Exception:
                    continue  # Try next URL
            
            if script_id not in scripts:
                warning(f"Failed to fetch script {script_id}")
        
        return scripts
    
    def _fetch_email_templates(self, template_ids: Set[str]) -> Dict[str, Any]:
        """
        Fetch email template definitions.
        
        Args:
            template_ids: Set of email template IDs/names to fetch
            
        Returns:
            Dictionary of email templates keyed by ID
        """
        templates = {}
        
        for template_id in template_ids:
            # Try fetching by ID
            url = f"{self.api_base_url}/openidm/config/emailTemplate/{template_id}"
            
            try:
                response = self.make_http_request(url, "GET", self.auth_headers)
                template_data = response.json()
                templates[template_id] = template_data
            except Exception as e:
                warning(f"Failed to fetch email template {template_id}: {e}")
        
        return templates
    
    def _fetch_themes(self, theme_ids: Set[str]) -> List[Any]:
        """
        Fetch theme data.
        
        Args:
            theme_ids: Set of theme IDs to fetch
            
        Returns:
            List of theme data
        """
        themes = []
        
        if not theme_ids:
            return themes
        
        # Fetch the themerealm config for the realm
        url = f"{self.api_base_url}/openidm/config/ui/themerealm?_fields=realm/{self.realm}"
        
        try:
            response = self.make_http_request(url, "GET", self.auth_headers)
            theme_data = response.json()
            
            # Extract realm-specific theme
            if isinstance(theme_data, dict) and "realm" in theme_data:
                realm_themes = theme_data.get("realm", {})
                if self.realm in realm_themes:
                    themes.append(realm_themes[self.realm])
        except Exception as e:
            warning(f"Failed to fetch themes: {e}")
        
        return themes
    
    def _fetch_saml_entities(self, entity_ids: Set[str]) -> Dict[str, Any]:
        """
        Fetch SAML entity configurations.
        
        Args:
            entity_ids: Set of SAML entity IDs to fetch
            
        Returns:
            Dictionary of SAML entities keyed by ID
        """
        entities = {}
        
        for entity_id in entity_ids:
            url = f"{self.api_base_url}/am/json/realms/root/realms/{self.realm}/realm-config/saml2/{entity_id}"
            
            try:
                response = self.make_http_request(url, "GET", self.auth_headers)
                entity_data = response.json()
                entities[entity_id] = entity_data
            except Exception as e:
                warning(f"Failed to fetch SAML entity {entity_id}: {e}")
        
        return entities
    
    def _fetch_social_providers(self, provider_ids: Set[str]) -> Dict[str, Any]:
        """
        Fetch social identity provider configurations.
        
        Args:
            provider_ids: Set of social provider IDs to fetch
            
        Returns:
            Dictionary of social providers keyed by ID
        """
        providers = {}
        
        for provider_id in provider_ids:
            # Social providers can be various types (google, facebook, etc.)
            # Try a generic approach
            url = f"{self.api_base_url}/am/json/realms/root/realms/{self.realm}/realm-config/services/SocialIdentityProviders/{provider_id}"
            
            try:
                response = self.make_http_request(url, "GET", self.auth_headers)
                provider_data = response.json()
                providers[provider_id] = provider_data
            except Exception as e:
                warning(f"Failed to fetch social provider {provider_id}: {e}")
        
        return providers


def create_journeys_export_command():
    """Create the journeys export command function"""
    def export_journeys(
        realm: str = typer.Option("alpha", "--realm", help="Target realm name (default: alpha)"),
        view : bool = typer.Option(None, "--view", help="View: all Journeys"),
        view_columns: str = typer.Option(None, "--view-columns", help="Comma-separated list of columns to display (e.g., '_id,name,active')"),
        version: str = typer.Option(None, "--version", help="Custom version name (default: auto)"),
        no_version: bool = typer.Option(False, "--no-version", help="Disable auto versioning for legacy filenames"),
        branch: str = typer.Option(None, "--branch", help="Git branch to use for export (Git mode only)"),
        commit: str = typer.Option(None, "--commit", help="Custom commit message (Git mode only)"),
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
        output_dir: str = typer.Option(
            None, "--dir", help="Output directory for JSON files"
        ),
        output_file: str = typer.Option(
            None, "--file", help="Output filename (without .json extension)"
        ),
        auth_mode: str = typer.Option(None, "--auth-mode", help="Auth mode override: service-account|onprem"),
        onprem_username: str = typer.Option(None, "--onprem-username", help="On-Prem username"),
        onprem_password: str = typer.Option(None, "--onprem-password", help="On-Prem password", hide_input=True),
        onprem_realm: str = typer.Option("root", "--onprem-realm", help="On-Prem realm"),
    ):
        """Export journeys configuration with full dependencies (Frodo v3+ format)"""
        exporter = JourneysExporter()
        exporter.realm = realm
        
        headers = {
            "Content-Type": "application/json",
            "Accept-API-Version": "resource=1.0",
        }
        
        # Custom response filter to fetch complete journey data with all dependencies
        def journey_export_filter(data):
            """Filter to fetch complete journey configurations with dependencies"""
            if not isinstance(data, dict) or "result" not in data:
                return data
            
            trees_list = data["result"]
            if not trees_list:
                return data
            
            # Get authentication details from exporter
            token, api_base_url = exporter.get_current_auth()
            if not token or not api_base_url:
                warning("Authentication not available for detailed journey fetch")
                return data
            
            # Store auth details in exporter for helper methods
            exporter.api_base_url = api_base_url
            exporter.auth_headers = {**headers, **exporter.build_auth_headers(token)}
            
            info(f"Fetching complete journey data for {len(trees_list)} trees with dependencies...")
            
            # Build Frodo v3+ structure
            trees_with_dependencies = {}
            
            for tree_summary in trees_list:
                tree_id = tree_summary.get("_id")
                if not tree_id:
                    continue
                
                info(f"Processing tree: {tree_id}")
                
                # Fetch complete tree configuration
                tree_url = f"{api_base_url}/am/json/realms/root/realms/{realm}/realm-config/authentication/authenticationtrees/trees/{tree_id}"
                
                try:
                    tree_response = exporter.make_http_request(tree_url, "GET", exporter.auth_headers)
                    tree_config = tree_response.json()
                    
                    # Fetch all nodes recursively
                    info(f"  Fetching nodes for {tree_id}...")
                    all_nodes = exporter._fetch_all_tree_nodes(tree_config)
                    
                    # Identify dependencies
                    info(f"  Identifying dependencies for {tree_id}...")
                    script_ids = exporter._identify_script_ids(all_nodes)
                    email_template_ids = exporter._identify_email_template_ids(all_nodes)
                    theme_ids = exporter._identify_theme_ids(all_nodes)
                    saml_entity_ids = exporter._identify_saml_entity_ids(all_nodes)
                    social_provider_ids = exporter._identify_social_provider_ids(all_nodes)
                    
                    # Fetch dependencies
                    scripts = {}
                    if script_ids:
                        info(f"  Fetching {len(script_ids)} scripts...")
                        scripts = exporter._fetch_scripts(script_ids)
                    
                    email_templates = {}
                    if email_template_ids:
                        info(f"  Fetching {len(email_template_ids)} email templates...")
                        email_templates = exporter._fetch_email_templates(email_template_ids)
                    
                    themes = []
                    if theme_ids:
                        info("  Fetching themes...")
                        themes = exporter._fetch_themes(theme_ids)
                    
                    saml_entities = {}
                    if saml_entity_ids:
                        info(f"  Fetching {len(saml_entity_ids)} SAML entities...")
                        saml_entities = exporter._fetch_saml_entities(saml_entity_ids)
                    
                    social_providers = {}
                    if social_provider_ids:
                        info(f"  Fetching {len(social_provider_ids)} social providers...")
                        social_providers = exporter._fetch_social_providers(social_provider_ids)
                    
                    # Build Frodo v3+ structure for this tree
                    tree_entry = {
                        "tree": tree_config,
                        "nodes": all_nodes,
                    }
                    
                    # Add optional sections only if they exist
                    if scripts:
                        tree_entry["scripts"] = scripts
                    if email_templates:
                        tree_entry["emailTemplates"] = email_templates
                    if themes:
                        tree_entry["themes"] = themes
                    if saml_entities:
                        tree_entry["saml2Entities"] = saml_entities
                    if social_providers:
                        tree_entry["socialIdentityProviders"] = social_providers
                    
                    # Use tree _id as key
                    trees_with_dependencies[tree_id] = tree_entry
                    
                except Exception as e:
                    warning(f"Failed to fetch complete data for tree '{tree_id}': {e}")
            
            # Return Frodo v3+ format: wrap in "trees" object
            return {"trees": trees_with_dependencies}
        
        exporter.export_data(
            command_name="journeys",
            api_endpoint=f"/am/json/realms/root/realms/{realm}/realm-config/authentication/authenticationtrees/trees?_queryFilter=true",
            headers=headers,
            view=view,
            view_columns=view_columns,
            jwk_path=jwk_path,
            client_id=client_id,
            sa_id=sa_id,
            base_url=base_url,
            project_name=project_name,
            output_dir=output_dir,
            output_file=output_file,
            auth_mode=auth_mode,
            onprem_username=onprem_username,
            onprem_password=onprem_password,
            onprem_realm=onprem_realm,
            response_filter=journey_export_filter,
            version=version,
            no_version=no_version,
            branch=branch,
            commit_message=commit,
        )

    return export_journeys
