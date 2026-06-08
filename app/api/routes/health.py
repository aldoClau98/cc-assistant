"""
Changelog
- 2026-06-08: revisione iniziale endpoint health
- 2026-06-08: rimosso timestamp statico
- 2026-06-08: mantenuto output minimale per controllo operativo
"""

from datetime import datetime, timezone

from fastapi import APIRouter, status

router = APIRouter()


@router.get("/health", status_code=status.HTTP_200_OK)
async def health_check():
    """
    Restituisce lo stato minimo del servizio.

    L'endpoint serve per verificare rapidamente che l'API sia raggiungibile
    e che il bootstrap applicativo sia attivo.
    """
    return {
        "status": "ok",
        "service": "cc-assistant",
        "version": "0.1.0",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
