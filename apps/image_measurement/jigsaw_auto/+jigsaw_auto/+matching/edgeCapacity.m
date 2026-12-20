function [scale,P]=edgeCapacity(P)
% Estimate remaining partner capacity with slack for missing neighbors.
N=size(P,1);
P=sqrt(P.*P');
scale=ones(N,1);
for k=1:6
 scale=sqrt(scale./(.1+P*scale));
end
end
