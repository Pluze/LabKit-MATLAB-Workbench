function info=referenceLayout(images,ref,live,grid)
% Only a well-supported reference may replace the independent layout.
info=struct('status','blind','message','','anchors',[],'layout',[],'turn',0);
if isempty(ref),return,end
info.status='fallback';info.message='Blind fallback: unusable reference';
if ischar(ref)||isstring(ref)
 try
  [ref,map,alpha]=imread(ref);
  if ~isempty(map),ref=ind2rgb(ref,map);end
  if ~isempty(alpha)
   ref=labkit.image.im2double(ref);opacity=labkit.image.im2double(alpha);
   ref=ref.*opacity+(1-opacity);
  end
 catch err
  info.message=['Blind fallback: cannot read reference (' err.identifier ')'];return
 end
end
if ~(isnumeric(ref)||islogical(ref))||~isreal(ref)||ndims(ref)>3||...
 ~ismember(size(ref,3),[1 3])||min(size(ref,[1 2]))<4||any(~isfinite(ref(:))),return,end
if size(ref,3)==1,ref=repmat(ref,1,1,3);end
n=numel(images);aspect=size(ref,2)/size(ref,1);
if isempty(grid)
 rows=find(mod(n,1:n)==0);cols=n./rows;
 [~,k]=min(abs(log((cols./rows)/aspect)));grid=[rows(k) cols(k)];
end
if abs(log(grid(2)/grid(1)/aspect))>log(1.2)
 info.message='Blind fallback: incompatible reference aspect ratio';return
end
camera=size(images{1},1)==181;
if camera,p=100;else,p=size(images{1},1)/2;end
if any(size(ref,[1 2])<4*grid)
 info.message='Blind fallback: insufficient reference resolution';return
end
ref=jigsaw_auto.pixels.resize(jigsaw_auto.pixels.singlePixels(ref),grid*p);
if ~isempty(live),live('Checking reference coverage',ref);end
target=zeros(n,144);query=zeros(4*n,144);usable=false(n,1);
ix=round(linspace(.34*p,.66*p,12));
for i=1:n
 [y,x]=ind2sub(grid,i);
 patch=ref((y-1)*p+ix,(x-1)*p+ix,:);
 usable(i)=max(patch(:))-min(patch(:))>.008 && max(std(reshape(patch,[],3)))>.001;
 target(i,:)=jigsaw_auto.matching.referenceDescriptor(patch);
end
if nnz(usable)<min(n,max(2,ceil(.1*n)))
 info.message='Blind fallback: too little visible artwork';return
end
for i=1:n
 a=images{i};
 if camera,a=jigsaw_auto.pixels.surround(a(1:180,1:180,:),[10 10],1);end
 for k=1:4
  query(4*i-4+k,:)=jigsaw_auto.matching.referenceDescriptor(a(p/2+ix,p/2+ix,:));a=rot90(a);
 end
end
C=inf(n);turn=zeros(n,'uint8');valid=find(usable);
for j=1:64:numel(valid)
 z=valid(j:min(j+63,end));
 D=max(0,sum(query.^2,2)+sum(target(z,:).^2,2)'-2*query*target(z,:)');
 [v,r]=min(reshape(D,4,n,[]),[],1);
 C(:,z)=reshape(v,n,[]);turn(:,z)=reshape(r,n,[]);
end
% Require mutual winners with a clear lead. Blank slots never compete.
[v,o]=mink(C,2,1);[~,slot]=min(C,[],2);
good=usable' & v(1,:)<.35 & v(1,:)<.8*v(2,:) & reshape(slot(o(1,:)),1,[])==1:n;
info.visible=nnz(usable);info.matches=nnz(good);info.worst=min(2,max(v(1,:)));info.median=median(v(1,valid));
j=find(good);i=o(1,j);idx=sub2ind([n n],i,j);
anchors=zeros(grid);anchors(j)=4*(i-1)+double(turn(idx));info.anchors=anchors;
if numel(j)<min(n,max(2,ceil(.1*n)))
 info.message='Blind fallback: weak reference agreement';return
end
info.status='partial';info.message='Blind layout: reference checked for orientation only';
% An isolated noisy patch can have a high residual even in a complete image.
if ~all(usable)||numel(j)<.65*n||mean(v(1,:)>.45)>.1,return,end
pairs=jigsaw_auto.assembly.assignRows(C);idx=sub2ind([n n],pairs(:,1),pairs(:,2));
if mean(C(idx)>.5)>.1||any(C(idx)>=1),return,end
L=zeros(grid);L(pairs(:,2))=4*(pairs(:,1)-1)+double(turn(idx));
info.layout=L;info.status='guided';info.message='Reference assignment';
end
