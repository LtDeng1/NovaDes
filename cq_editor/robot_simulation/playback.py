"""Recorded poses and playback for the currently selected robot."""

from math import floor

SEGMENT_MS = 1400


class PlaybackMixin:
    def _capture(self):
        session = self.current
        if session is None:
            return
        session.poses.append(dict(session.positions))
        self.recorded.addItem(f"姿态 {len(session.poses)}")
        self.recorded.setCurrentIndex(len(session.poses) - 1)
        self._update_actions()

    def _select_pose(self, index):
        session = self.current
        if session is None or not 0 <= index < len(session.poses):
            return
        self._pause()
        self._show_pose(dict(session.poses[index]), session)

    def _clear_poses(self):
        session = self.current
        if session is None:
            return
        self._pause()
        session.poses.clear()
        self.recorded.clear()
        self._update_actions()

    def _rebuild_poses(self, session):
        """Shows the poses of a robot that was just selected."""
        blocked = self.recorded.blockSignals(True)
        self.recorded.clear()
        for number in range(1, len(session.poses) + 1):
            self.recorded.addItem(f"姿态 {number}")
        if session.poses:
            self.recorded.setCurrentIndex(len(session.poses) - 1)
        self.recorded.blockSignals(blocked)

    def _play(self):
        session = self.current
        if session is None:
            return
        if self.timer.isActive():
            self._pause()
        elif len(session.poses) >= 2:
            self.clock.start()
            self.timer.start()
            self._tick()
            self._update_actions()

    def _tick(self):
        session = self.current
        if session is None:
            self._pause()
            return
        progress = self.clock.elapsed() / SEGMENT_MS
        index = floor(progress)
        if index >= len(session.poses) - 1:
            self.recorded.setCurrentIndex(len(session.poses) - 1)
            self._show_pose(dict(session.poses[-1]), session)
            self._pause()
            return
        start, end = session.poses[index:index + 2]
        weight = progress - index
        self.recorded.setCurrentIndex(index)
        self._show_pose(
            {name: value + weight * (end[name] - value)
             for name, value in start.items()},
            session,
        )
