"""Operator-configured isolated test UI; no ambient or personal credentials.

Nothing is enabled by default. .test origins cannot enable customer production
sites. Tests inject their private ephemeral runtime and simulated object store.
"""
import json
import os
from operator_secrets import private_file as _private_file,configured_master_keys
from customer_auth import CustomerAuth
from customer_sites import CustomerSites
from infrastructure_configuration import configured_external_store
from guard_application import GuardApplication
from monitoring_service import MonitoringService
from guard_assets import GuardAssetDirectory
from wordpress_rest_gateway import WordPressRESTGateway
from runtime_state import require_existing_guard_state


def configured_guard_application(*,package_context_factory=None):
    if os.environ.get('FG_AUTOFIX_PRODUCTION_AUTHORIZED')=='1':
        if package_context_factory is not None:raise PermissionError('Production package updates remain disabled')
        from wordpress_production import configured_production_application
        return configured_production_application()
    if os.environ.get('FG_GUARD_TEST_UI')!='1':return None
    names=('FG_CUSTOMER_AUTH_DB','FG_CUSTOMER_DATA_ROOT','FG_MONITOR_DB','FG_GUARD_TEST_ORIGINS',
           )
    if not all(os.environ.get(name) for name in names):return None
    source=os.environ.get('FG_GUARD_S3_SECRET_SOURCE','file')
    if source=='file' and not all(os.environ.get(name) for name in
        ('FG_GUARD_S3_CREDENTIALS_FILE','FG_GUARD_S3_ENDPOINT','FG_GUARD_S3_BUCKET')):return None
    if source not in ('file','streamlit'):raise ValueError('Unreviewed backup secret source')
    if not (os.environ.get('FG_GUARD_KEY_DIRECTORY') or os.environ.get('FG_GUARD_MASTER_KEY_FILE')):return None
    origins=json.loads(os.environ['FG_GUARD_TEST_ORIGINS'])
    if type(origins) is not list or not origins:raise ValueError('Explicit isolated test sites required')
    # Validate the immutable mutation allowlist before loading any secrets/SDK.
    from wordpress_execution_gate import _origin
    from urllib.parse import urlsplit
    if any(type(origin) is not str or not urlsplit('https://'+_origin(origin)).hostname.endswith('.test') for origin in origins):
        raise ValueError('Only isolated .test sites may be enabled')
    require_existing_guard_state()  # Validate all state before secrets or constructors.
    key_id=os.environ.get('FG_GUARD_KEY_ID','test-v1')
    master_keys=configured_master_keys()
    store=configured_external_store()
    auth=CustomerAuth(os.environ['FG_CUSTOMER_AUTH_DB'])
    sites=CustomerSites(auth,os.environ['FG_CUSTOMER_DATA_ROOT'],master_keys,active_key_id=key_id,
                        object_store=store,gateway_factory=WordPressRESTGateway)
    monitor=MonitoringService(GuardAssetDirectory(sites),os.environ['FG_MONITOR_DB'])
    return GuardApplication(sites,monitor,authorized_test_origins=origins,
                            allow_registration=os.environ.get('FG_CUSTOMER_REGISTRATION')=='1',package_context_factory=package_context_factory)
