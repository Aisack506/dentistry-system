# app/models_registry.py
from app.core.database import Base  # noqa: F401
from app.modules.auth import models as auth_models  # noqa: F401
from app.modules.users_clinic import models as users_clinic_models  # noqa: F401
from app.modules.clinical import models as clinical_models  # noqa: F401
from app.modules.treatment_plans import models as treatment_plans_models  # noqa: F401
from app.modules.appointments import models as appointments_models  # noqa: F401
from app.modules.billing import models as billing_models  # noqa: F401