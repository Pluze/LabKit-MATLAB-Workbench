function board = orientFrame(board)
% Four global turns have identical evidence. Keep as many pieces as
% possible in their measured orientation. In a tie, start at the
% first detected piece so beam traversal and roundoff cannot decide.
poses = board(board>0)-1;
turns = mod(-min(poses)+(0:3),4);
[~,best] = max(sum(mod(poses(:)+turns,4)==0,1));
board = jigsaw_auto.assembly.turnBoard(board,turns(best));
end
