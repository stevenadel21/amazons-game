class BoardAdapter:

    directions = {
        'up' : (-1, 0), 
        'down' : (1, 0),  
        'left' : (0, -1), 
        'right' : (0, 1),  
        'up-left' : (-1, -1),
        'up-right' : (-1, 1), 
        'down-left' : (1, -1), 
        'down-right' : (1, 1)   
    }

    def __init__(self, board):
        self.board = board

    def is_empty(self, row, col):
        return self.board[row][col] == 0

    def get_cell(self, row, col):
        return self.board[row][col]

    def get_rows(self):
        return len(self.board)

    def get_cols(self):
        return len(self.board[0])

    def get_reachable_squares(self, row, col, direction):
        results = []
        curr_row = row
        curr_col = col

        while True:

            new_row = curr_row + self.directions[direction][0]
            new_col = curr_col + self.directions[direction][1]

            if new_row < 0 or new_row >= self.get_rows():
                break
            
            if new_col < 0 or new_col >= self.get_cols():
                break
            
            if self.is_empty(new_row, new_col):
                results.append((new_row, new_col))
                curr_row = new_row
                curr_col = new_col
            else:
                break
        return results


    def get_all_reachable_squares(self, row, col, player):

        if row < 0 or row >= self.get_rows():
            raise ValueError("Invalid row position")

        if col < 0 or col >= self.get_cols():
           raise ValueError("Invalid Column position")

        if self.get_cell(row, col) not in (0, player) :
            raise ValueError("Invalid starting position")

        results = []

        for key in self.directions:
            positions = self.get_reachable_squares(row, col, key)
            results.extend(positions)

        return results
        



            