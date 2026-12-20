function [cost,confidence]=seamConsensus(base,arc,context,shape,f)
% Estimate the reliability of each edge from independent relative scores.
% A flat cost curve must not produce a confident match just because of rank.
D=cat(3,base,arc,context,shape);N=numel(f);
for k=1:size(D,3)
 a=D(:,:,k);q=sort(a,2);lo=q(:,1);scale=max(eps,median(q,2)-lo);
 rel=(a-lo)./scale;
 D(:,:,k)=(rel+rel')/2;
end
% A robust vote limits the effect of an isolated very good/bad modality.
mix=(D(:,:,1)+median(D(:,:,2:4),3))/2;
valid=isfinite(base);mix(~valid)=inf;
q=mink(mix,3,2);gap=q(:,2)-q(:,1);
temp=max(median(q(:,3)-q(:,1)),eps);
confidence=gap./(gap+temp);
% Symmetric matrix balancing spreads demand over alternative partners.
% Border states can abstain instead of claiming a false interior contact.
p=exp(-(mix-min(mix,[],2))/temp);p=sqrt(p.*p');
p(1:N+1:end)=exp(-(f(:)/4.5).^2);
for k=1:15
 d=1./sqrt(max(eps,sum(p,2)));p=p.*d.*d';
end
cost=(mix-temp*log(max(eps,p)))/2;
cost(~valid)=inf;
end
