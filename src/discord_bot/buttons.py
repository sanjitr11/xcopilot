"""Button and modal handlers: Approve, Edit, Regenerate, Skip."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Callable, Coroutine

import discord
from discord import ButtonStyle, Interaction
from discord.ui import Button, Modal, TextInput, View

logger = logging.getLogger(__name__)


# ─── Edit modal ───────────────────────────────────────────────────────────────

class EditModal(Modal, title="Edit Reply Draft"):
    draft_input: TextInput = TextInput(
        label="Your reply",
        style=discord.TextStyle.paragraph,
        max_length=280,
        required=True,
    )

    def __init__(self, current_text: str, on_submit: Callable[[str], Coroutine]) -> None:
        super().__init__()
        self.draft_input.default = current_text
        self._on_submit = on_submit

    async def on_submit(self, interaction: Interaction) -> None:
        await interaction.response.defer()
        await self._on_submit(self.draft_input.value)


# ─── Action buttons view ──────────────────────────────────────────────────────

class DraftView(View):
    """Approve / Edit / Regenerate / Skip button row.

    All callbacks are injected so this view is stateless w.r.t. business logic.
    """

    def __init__(
        self,
        *,
        on_approve: Callable[[Interaction], Coroutine],
        on_edit: Callable[[Interaction], Coroutine],
        on_regenerate: Callable[[Interaction], Coroutine],
        on_skip: Callable[[Interaction], Coroutine],
        regen_count: int = 0,
        max_regens: int = 3,
        disabled: bool = False,
    ) -> None:
        super().__init__(timeout=None)  # persistent — no timeout

        self._on_approve = on_approve
        self._on_edit = on_edit
        self._on_regenerate = on_regenerate
        self._on_skip = on_skip

        regen_exhausted = regen_count >= max_regens

        approve_btn = Button(
            label="Approve",
            style=ButtonStyle.success,
            emoji="✅",
            custom_id="approve",
            disabled=disabled,
        )
        approve_btn.callback = self._approve_cb

        edit_btn = Button(
            label="Edit",
            style=ButtonStyle.primary,
            emoji="✏️",
            custom_id="edit",
            disabled=disabled,
        )
        edit_btn.callback = self._edit_cb

        regen_btn = Button(
            label=f"Regenerate ({regen_count}/{max_regens})",
            style=ButtonStyle.secondary,
            emoji="🔄",
            custom_id="regenerate",
            disabled=disabled or regen_exhausted,
        )
        regen_btn.callback = self._regenerate_cb

        skip_btn = Button(
            label="Skip",
            style=ButtonStyle.danger,
            emoji="⏭️",
            custom_id="skip",
            disabled=disabled,
        )
        skip_btn.callback = self._skip_cb

        self.add_item(approve_btn)
        self.add_item(edit_btn)
        self.add_item(regen_btn)
        self.add_item(skip_btn)

    async def _approve_cb(self, interaction: Interaction) -> None:
        await self._on_approve(interaction)

    async def _edit_cb(self, interaction: Interaction) -> None:
        await self._on_edit(interaction)

    async def _regenerate_cb(self, interaction: Interaction) -> None:
        await self._on_regenerate(interaction)

    async def _skip_cb(self, interaction: Interaction) -> None:
        await self._on_skip(interaction)


def disabled_view() -> View:
    """Return an empty view (removes all buttons)."""
    return View()
