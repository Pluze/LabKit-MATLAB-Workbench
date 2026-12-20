function board=turnBoard(board,turns)
board=rot90(board,turns);
occupied=board>0;
pose=board(occupied)-1;
board(occupied)=pose-mod(pose,4)+mod(pose+turns,4)+1;
end
