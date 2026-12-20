function [f,t,agreement]=consensusTypes(frames,f,t)
% Consensus over independent fitted planes, based on material near the edge.
types=zeros(numel(t),numel(frames)+1);types(:,1)=t;
depth=types;depth(:,1)=f;
for k=1:numel(frames)
 [~,v,s]=jigsaw_auto.matching.cutFeatures(frames(k).mask);
 s(v<4)=0;types(:,k+1)=s;depth(:,k+1)=v;
end
f=median(depth,2);t=sign(sum(types,2));t(f<4.5)=0;
agreement=abs(mean(types,2));
end
