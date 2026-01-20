import time
from trxo.auth.service_account import ServiceAccountAuth
from trxo.utils.config_store import ConfigStore
from trxo.utils.console import error, success


class TokenManager:
    def __init__(self, config_store: ConfigStore):
        self.config_store = config_store

    def get_token(self, project_name: str) -> str:
        """Get a valid access token asynchronously, refreshing if necessary"""
        # Check if we have a valid token
        token_data = self.config_store.get_token(project_name)
        current_time = int(time.time())

        # Print token details for debugging
        # if token_data:
        #     print("Token Details")
        #     expiry = token_data.get("expires_at")
        #     created_at = token_data.get("created_at")
        #     print("created_at :", time.ctime(created_at))
        #     print("expiry :", time.ctime(expiry))
        #     print("current_time :", time.ctime(current_time))
        #     print("-" * 50)

        if (
            token_data and current_time < token_data.get("expires_at", 0) - 60
        ):  # 60s buffer
            return token_data["access_token"]

        # Need to get a new token
        config = self.config_store.get_project_config(project_name)
        if not config:
            error(f"No configuration found for project '{project_name}'")
            raise ValueError(f"Project '{project_name}' not configured")

        has_core = all(key in config for key in ["client_id", "sa_id", "token_url"])
        has_jwk = ("jwk" in config) or ("jwk_path" in config)
        if not (has_core and has_jwk):
            error(
                "Missing authentication configuration. Run 'trxo config setup' first."
            )
            raise ValueError("Missing authentication configuration")

        try:
            # Prefer JWK from keyring; if absent, fall back to file path content
            jwk_content = None
            try:
                import keyring
                jwk_content = keyring.get_password(f"trxo:{project_name}:jwk", "jwk")
            except Exception:
                jwk_content = None

            auth = ServiceAccountAuth(
                jwk_path=config.get("jwk_path", ""),
                client_id=config["client_id"],
                sa_id=config["sa_id"],
                token_url=config["token_url"],
                jwk_content=jwk_content,
            )

            token_response = auth.get_access_token()
            # print(token_response)

            # expires_in = 180
            expires_in = token_response.get("expires_in", 899)
            expires_at = current_time + expires_in

            # Save token with expiry info
            token_data = {
                "access_token": token_response["access_token"],
                "expires_in": expires_in,
                "expires_at": expires_at,
                "created_at": current_time,
            }

            self.config_store.save_token(project_name, token_data)
            success(f"Token refreshed for project '{project_name}'")

            return token_data["access_token"]

        except Exception as e:
            error(f"Failed to get access token: {str(e)}")
            raise
