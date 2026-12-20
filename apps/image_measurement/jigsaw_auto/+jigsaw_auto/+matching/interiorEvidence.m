function D=interiorEvidence(images,masks)
% Two disjoint interior strips. Sample between the corners and the tab.
n=numel(images);p=size(images{1},1)/2;
D=nan(4*n,12,2);
for start=1:256:n
 ids=start:min(n,start+255);offset=4*p*p*(0:numel(ids)-1);
 I=cat(4,images{ids});mask=cat(3,masks{ids});
 index=reshape(1:4*p*p,2*p,2*p);
 cols=round(p*[.15 .28 .72 .85]+.5)+p/2;
 for d=1:4
  for s=1:2
   depth=max(4,round(p*s/8));
   if s==2,depth=max(6,depth);end
   samples=index(p/2+depth+(1:2),cols);
   q=samples(:)+offset;
   for ch=1:3
    v=labkit.image.im2double(I(q+4*p*p*(ch-1)));v(~mask(q))=NaN;
    D(4*(ids-1)+d,4*(ch-1)+(1:4),s)=reshape(mean(reshape(v,2,[]),'omitnan'),4,[])';
   end
  end
  index=rot90(index);
 end
end
end
