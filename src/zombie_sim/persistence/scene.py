"""Request-owned scene reconstruction; complete history remains in its query port.

The ledger's compressed JSON and integrity checks still decode whole anchors and
patches. This projection avoids copying discarded intents/occurrences after that
verification. It never changes the stored bytes or the full-state query contract.
"""
from __future__ import annotations


class SceneHistoryProjection:
    """Consume private decoded records and materialize only referenced actions."""
    def __init__(self, state):
        self.state = state
        self._occurrence_patches = []
        self.state.pop('intents', None)

    @staticmethod
    def select(state):
        """Shallow selection; the caller must own or copy the returned values."""
        result = dict(state)
        active = {agent.get('active_action') for agent in state.get('agents', {}).values()
                  if agent.get('active_action')}
        result.pop('intents', None)
        if 'occurrences' in result:
            result['occurrences'] = {key: value for key, value in result['occurrences'].items() if key in active}
        return result

    @staticmethod
    def _apply_owned(state, operation):
        # Values came from a fresh JSON decode and have no external owners.
        path = operation[1]
        parent = state
        for key in path[:-1]:
            parent = parent.setdefault(key, {})
        if operation[0] == 'remove':
            parent.pop(path[-1], None)
        else:
            parent[path[-1]] = operation[2]

    def apply(self, operations):
        for operation in operations:
            path = operation[1]
            if not path:
                self.state = operation[2]
                self.state.pop('intents', None)
                self._occurrence_patches.clear()
            elif path[0] == 'intents':
                continue
            elif path[0] == 'occurrences':
                self._occurrence_patches.append(operation)
            else:
                self._apply_owned(self.state, operation)

    def finish(self, *, check_cancelled=None):
        result = self.select(self.state)
        active = {agent.get('active_action') for agent in result.get('agents', {}).values()
                  if agent.get('active_action')}
        for operation in self._occurrence_patches:
            if check_cancelled: check_cancelled()
            path = operation[1]
            if len(path) == 1:
                if operation[0] == 'remove':
                    result.pop('occurrences', None)
                else:
                    result['occurrences'] = {key: value for key, value in operation[2].items() if key in active}
            elif path[1] in active:
                self._apply_owned(result, operation)
            elif 'occurrences' not in result and len(path) > 1:
                # apply_patch creates the parent even for a removed absent key.
                result['occurrences'] = {}
        self.state = result
        self._occurrence_patches.clear()
        return result
