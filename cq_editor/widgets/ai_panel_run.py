# -*- coding: utf-8 -*-
"""Plan and queue wiring for the assistant panel.

Split out of ``ai_assistant_panel`` so both files stay under the 300-line limit.
The panel owns the widgets; this mixin forwards their actions to the presenter,
which owns the runtime.  Nothing here caches queue or plan state.
"""


class RunPanelsMixin:
    """``set_plan`` / ``set_queue`` and the queue-panel commands."""

    # ------------------------------------------------------------------
    # Projection updates (called by the presenter)
    # ------------------------------------------------------------------
    def set_plan(self, steps, running=False):
        self.plan_panel.set_plan(steps, running)

    def set_queue(self, items, auto_drain=True, pause_reason=""):
        self.queue_panel.set_items(items, auto_drain, pause_reason)

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def _queue_action(self, name, *args):
        controller = getattr(self.presenter, "controller", None)
        method = getattr(controller, name, None)
        if callable(method):
            method(*args)

    def _on_queue_remove(self, item_id):
        self._queue_action("remove_queued", item_id)

    def _on_queue_move(self, item_id, before_id):
        self._queue_action("move_queued", item_id, before_id)

    def _on_queue_send_now(self, item_id):
        self._queue_action("send_queued_now", item_id)

    def _on_queue_resume(self):
        self._queue_action("resume_queue")

    def _on_queue_edit(self, item_id):
        """Editing a queued prompt moves it back into the composer."""
        for item in self.queue_panel.items():
            if item.get("id") == item_id:
                self.focus_prompt(str(item.get("text") or ""))
                self._queue_action("remove_queued", item_id)
                return

    # ------------------------------------------------------------------
    # Composer
    # ------------------------------------------------------------------
    def _submit_prompt(self):
        """Sends the composer text; a busy run queues it instead of refusing."""
        prompt = self.text_input.toPlainText().strip()
        if not prompt:
            return
        if self.presenter is None:
            self.chat_view.append_notice("Agent 未初始化，无法发送。", "error")
            return
        if not self.presenter.submit(prompt):
            self.text_input.setFocus()
            return
        self.text_input.clear()
        self.promptSubmitted.emit(prompt, self.selected_model)
        if not self._busy:
            self.set_status("busy", "思考中…")

    def _on_send_clicked(self):
        if self._busy and self.presenter is not None:
            self.presenter.cancel()
            return
        self._submit_prompt()
