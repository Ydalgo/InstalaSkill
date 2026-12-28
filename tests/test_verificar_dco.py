# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Prueba de contrato para scripts/verificar_dco.py."""

from __future__ import annotations

from pathlib import Path


def test_verificar_dco_script_exists() -> None:
    path = Path("scripts/verificar_dco.py")
    assert path.is_file()
    assert path.stat().st_size > 0
