"""The bundled sample robot: loading it, and when it steps aside.

The sample is a preview of the plugin rather than part of a task's model, so
a new model takes over the shared viewport while the dock stays open.  Mixed
into :class:`~cq_editor.robot_simulation.panel.RobotDock`.
"""


class SampleMixin:
    def load_example(self):
        self._load(self.package / "example.urdf")

    def remove_example(self, *_):
        """Drops every loaded copy of the bundled sample.

        The dock stays open and 「载入示例」 loads the sample again.  URDFs
        the user opened are their documents rather than the initial sample,
        so they are kept and stay in the viewport.
        """
        if self._disposed:
            return
        sample = (self.package / "example.urdf").resolve()
        matches = [
            session for session in self.sessions
            if session.path.resolve() == sample
        ]
        if not matches:
            return
        for session in matches:
            self._drop_session(session)
        self.status.setText("新模型已生成，示例已移除。点「载入示例」可重新显示。")
        # The new model's first fit counted the sample; fit again without it.
        if self.tree.CQ.childCount():
            self.viewer.fit()
