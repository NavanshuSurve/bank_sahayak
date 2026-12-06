from django.apps import AppConfig


class BankingConfig(AppConfig):
    name = 'banking'

    def ready(self):
        # Django imports only the app's root ``models`` module while
        # populating the app registry; import the feature model modules so
        # every model of the ``banking`` app is registered.
        from .accounts import models as accounts_models  # noqa: F401
        from .transactions import models as transactions_models  # noqa: F401
        from .loans import models as loans_models  # noqa: F401
        from .service_requests import (  # noqa: F401
            models as service_requests_models,
        )
        from .cards import models as cards_models  # noqa: F401
        from .beneficiaries import models as beneficiaries_models  # noqa: F401
        from .approvals import models as approvals_models  # noqa: F401
