# app/models_registry.py
from app.core.database import Base  # noqa: F401
from app.modules.auth import models as auth_models  # noqa: F401
from app.modules.users import models as users_models  # noqa: F401
from app.modules.catalog import models as catalog_models
from app.modules.doctors import models as doctors_models # noqa: F401
from app.modules.patients import models as patients_models # noqa: F401
from app.modules.clinical import models as clinical_models  # noqa: F401
from app.modules.treatment_plans import models as treatment_plans_models  # noqa: F401
from app.modules.appointments import models as appointments_models  # noqa: F401
from app.modules.billing import models as billing_models  # noqa: F401