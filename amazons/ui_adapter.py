from game_engine.board import Board

class UIBoardAdapter:

    def __init__(self, board=None):
        self.engine = board if board is not None else Board()

    @property
    def g(self):
        return self.engine.to_grid()

    @property
    def hist(self):
        return self.engine._history

    def reach(self, square, ignore=None):
        start = self.engine.sq(*square)
        ignored = self.engine.sq(*ignore) if ignore is not None else None

        reachable = []

        for ray in self.engine.rays[start]:
            for target in ray:
                if target == ignored:
                    reachable.append(self.engine.rc(target))
                    continue

                if self.engine.cells[target] != 0:
                    break

                reachable.append(self.engine.rc(target))
        return reachable



    def legal_moves(self, player):
        return [
            self.engine.move_to_rc(move)
            for move in self.engine.legal_moves(player)
        ]



    def apply(self, move):
        self.engine.apply(self.engine.move_from_rc(move))


    def undo(self):
        return self.engine.undo()


    def copy(self):
        return UIBoardAdapter(self.engine.copy())