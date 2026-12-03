"""Configuration for the NCI computation service.

Only non-secret defaults live here. Secrets (database URLs, data-provider
credentials) are supplied by the environment and never logged.
"""

from typing import List, Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="NCI_", extra="ignore")

    environment: str = "development"
    version: str = "0.6.0"
    log_level: str = "info"

    # Read-only analytical connection string for workers and services. Write
    # access, where needed, uses a separate privileged connection that is never
    # exposed to request handlers.
    database_url: Optional[str] = None

    # Data products are written to the local object store by default. Supabase
    # Storage is only used when object_store is explicitly set to "supabase".
    data_root: str = "data"
    object_store: str = "local"
    supabase_url: Optional[str] = None
    supabase_service_role_key: Optional[str] = None
    storage_bucket: str = "nci-datasets"

    # Alert approval credentials. Two separate secrets keep review and approval
    # separable; when neither is set, the approval route refuses every write.
    risk_reviewer_key: Optional[str] = None
    risk_approver_key: Optional[str] = None

    # Stage 13 administration credential. The Next.js console holds it on the
    # server and forwards it only for operational actions (manual sync,
    # provider enable/disable). When unset, every /admin route refuses.
    admin_key: Optional[str] = None

    def configuration_errors(self) -> List[str]:
        """Problems that should stop a production API from starting.

        Messages name environment variables and never include their values.
        """
        errors: List[str] = []
        if self.environment == "production" and not self.database_url:
            errors.append(
                "NCI_DATABASE_URL is required in production; the API has no data source without it."
            )
        if self.object_store not in ("local", "supabase"):
            errors.append("NCI_OBJECT_STORE must be 'local' or 'supabase'.")
        if self.object_store == "supabase" and not (
            self.supabase_url and self.supabase_service_role_key
        ):
            errors.append(
                "NCI_OBJECT_STORE=supabase requires NCI_SUPABASE_URL and "
                "NCI_SUPABASE_SERVICE_ROLE_KEY."
            )
        return errors


settings = Settings()
