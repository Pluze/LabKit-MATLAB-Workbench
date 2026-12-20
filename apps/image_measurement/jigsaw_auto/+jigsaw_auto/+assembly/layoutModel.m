function [S,B]=layoutModel(L,C,f,rel)
% Shared boundary and directed seam costs for complete photo layouts.
[S,b,in]=jigsaw_auto.assembly.LayoutSearch.states(C,f,rel);
[R,K]=size(L);[y,x]=ndgrid(1:R,1:K);
border=[y(:)==1,x(:)==K,y(:)==R,x(:)==1];
i=(0:numel(f)-1)';
F=f(4*floor(i/4)+mod(i+(0:3),4)+1);
B=double(border)*b'+double(~border)*in'+...
  2*(double(border)*double(F>12)'+double(~border)*double(F<5)');
end
