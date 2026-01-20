from typing import Optional
import typer
from trxo.utils.config_store import ConfigStore
from trxo.auth.token_manager import TokenManager
from trxo.utils.console import success, error, info
from trxo.commands.config import setup

app = typer.Typer(help="Authentication commands")
config_store = ConfigStore()
token_manager = TokenManager(config_store)


@app.command()
def authenticate(
    jwk_path: Optional[str] = typer.Option(
        None, "--jwk-path", help="Path to JWK private key file"
    ),
    client_id: Optional[str] = typer.Option(None, "--client-id", help="Client ID"),
    sa_id: Optional[str] = typer.Option(None, "--sa-id", help="Service Account ID"),
    base_url: Optional[str] = typer.Option(
        None, "--base-url", help="Base URL for ForgeRock instance"
    ),
    auth_mode: Optional[str] = typer.Option(
        None, "--auth-mode", help="Authentication mode override: service-account or onprem"
    ),
    onprem_username: Optional[str] = typer.Option(None, "--onprem-username", help="On-Prem username"),
    onprem_password: Optional[str] = typer.Option(None, "--onprem-password", help="On-Prem password", hide_input=True),
    onprem_realm: Optional[str] = typer.Option("root", "--onprem-realm", help="On-Prem realm"),
):
    """Authenticate and get access token (service-account) or session (onprem)"""
    current_project = config_store.get_current_project()

    if not current_project:
        error("No active project. Run 'trxo project create <name>' first")
        raise typer.Exit(1)

    # If arguments provided, update config first
    if any([jwk_path, client_id, sa_id, base_url]):

        info("Updating configuration with provided arguments...")
        try:
            # Call setup with the provided arguments
            ctx = typer.Context(setup)
            ctx.invoke(
                setup,
                jwk_path=jwk_path,
                client_id=client_id,
                sa_id=sa_id,
                base_url=base_url,
            )
        except Exception as e:
            error(f"Failed to update configuration: {str(e)}")
            raise typer.Exit(1)

    # Determine auth mode (pipeline/args > project config default)
    mode = (auth_mode or (config_store.get_project_config(current_project) or {}).get("auth_mode", "service-account")).lower()

    if mode == "service-account":
        try:
            token = token_manager.get_token(current_project)
            success(f"Authenticated (service-account) for project '{current_project}'")
            info("Token cached and ready for use")
        except Exception as e:
            error(f"Authentication failed: {str(e)}")
            raise typer.Exit(1)
    elif mode == "onprem":
        from trxo.auth.onprem import OnPremAuth
        cfg = config_store.get_project_config(current_project) or {}
        base = base_url or cfg.get("base_url")
        if not base:
            error("Base URL is required for onprem auth. Use --base-url or run 'trxo config setup --auth-mode onprem'")
            raise typer.Exit(1)

        realm = onprem_realm or cfg.get("onprem_realm", "root")
        user = onprem_username or cfg.get("onprem_username") or typer.prompt("On-Prem username", default="amAdmin")
        pwd = onprem_password or typer.prompt("On-Prem password", hide_input=True)
        try:
            client = OnPremAuth(base_url=base, realm=realm)
            data = client.authenticate(username=user, password=pwd)
            token_id = data.get("tokenId")
            if token_id:
                success(f"Authenticated (onprem) for project '{current_project}'")
                info("Session token acquired (not persisted). Use it to call AM endpoints if needed.")
                info("Tip: pass it via 'iPlanetDirectoryPro' cookie header in subsequent calls.")
            else:
                error("On-Prem authentication failed to return tokenId")
                raise typer.Exit(1)
        except Exception as e:
            error(f"On-Prem authentication failed: {str(e)}")
            raise typer.Exit(1)
    else:
        error("Invalid auth mode. Use --auth-mode 'service-account' or 'onprem'")
        raise typer.Exit(1)
