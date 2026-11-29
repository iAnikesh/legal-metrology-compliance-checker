"""
External service HTTP clients using dependency injection.
These clients wrap calls to Vision, Extraction, Rules, Ingredient, and Report services.
"""
import httpx
from typing import Optional, Dict, Any
from backend.app.core.config import settings


class ServiceClient:
    """Base HTTP client for external microservices."""

    def __init__(self, base_url: str, timeout: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def _post(self, path: str, **kwargs) -> Optional[Dict[str, Any]]:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(f"{self.base_url}{path}", **kwargs)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPStatusError as exc:
            return {"error": str(exc), "status_code": exc.response.status_code}
        except Exception as exc:
            return {"error": str(exc)}

    async def _get(self, path: str, **kwargs) -> Optional[Dict[str, Any]]:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(f"{self.base_url}{path}", **kwargs)
                response.raise_for_status()
                return response.json()
        except Exception as exc:
            return {"error": str(exc)}


class VisionServiceClient(ServiceClient):
    def __init__(self):
        super().__init__(settings.VISION_SERVICE_URL)

    async def analyze_image(self, image_path: str) -> Dict[str, Any]:
        return await self._post("/analyze", json={"image_path": image_path}) or {}


class ExtractionServiceClient(ServiceClient):
    def __init__(self):
        super().__init__(settings.EXTRACTION_SERVICE_URL)

    async def extract(self, ocr_text: str) -> Dict[str, Any]:
        return await self._post("/extract", json={"text": ocr_text}) or {}


class RulesServiceClient(ServiceClient):
    def __init__(self):
        super().__init__(settings.RULES_SERVICE_URL)

    async def check(self, extracted_data: Dict[str, Any]) -> Dict[str, Any]:
        return await self._post("/check", json=extracted_data) or {}


class IngredientServiceClient(ServiceClient):
    def __init__(self):
        super().__init__(settings.INGREDIENT_SERVICE_URL)

    async def lookup(self, ingredient_names: list) -> Dict[str, Any]:
        return await self._post("/lookup", json={"ingredients": ingredient_names}) or {}


class ReportServiceClient(ServiceClient):
    def __init__(self):
        super().__init__(settings.REPORT_SERVICE_URL)

    async def generate(self, scan_id: str) -> Dict[str, Any]:
        return await self._get(f"/report/{scan_id}") or {}


# ---------------------------------------------------------------------------
# FastAPI dependency functions
# ---------------------------------------------------------------------------

def get_vision_client() -> VisionServiceClient:
    return VisionServiceClient()


def get_extraction_client() -> ExtractionServiceClient:
    return ExtractionServiceClient()


def get_rules_client() -> RulesServiceClient:
    return RulesServiceClient()


def get_ingredient_client() -> IngredientServiceClient:
    return IngredientServiceClient()


def get_report_client() -> ReportServiceClient:
    return ReportServiceClient()
