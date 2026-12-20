function result=verifyExchange(board,proposal,mate,primary,rim)
% A single adjacent exchange shares one seam between its two cells. Require
% independent support before allowing that local move to undo a whole board.
result=proposal;
if isempty(board) || ~all(board(:)),return,end
for turn=0:3
 aligned=rot90(proposal,turn);
 if ~isequal(size(board),size(aligned)),continue,end
 aligned=4*floor((aligned-1)/4)+mod(aligned-1+turn,4)+1;
 changed=find(board~=aligned);
 if numel(changed)~=2,continue,end
 [y,x]=ind2sub(size(board),changed);
 if abs(diff(y))+abs(diff(x))~=1,continue,end
 if ~isequal(ceil(board(changed)/4),flip(ceil(aligned(changed)/4))),continue,end
 previous=jigsaw_auto.assembly.layoutSupport(board,mate);
 current=jigsaw_auto.assembly.layoutSupport(aligned,mate);
 if current<previous || (current==previous && ...
   jigsaw_auto.assembly.frameEnergy(aligned,primary,rim)>=jigsaw_auto.assembly.frameEnergy(board,primary,rim))
  result=board;
 end
 return
end
end
