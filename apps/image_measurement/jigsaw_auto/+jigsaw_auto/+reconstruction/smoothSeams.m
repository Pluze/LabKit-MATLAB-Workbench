function out=smoothSeams(image,labels,layout)
% Reconstruct a band on BOTH faces from directional color continuations.
[h,w,c]=size(image);
if c==3 && nnz(layout)>=4,image=balance(image,labels,layout);end
out=image;
pitch=h/size(layout,1);r=max(2,round(.05*pitch));reach=4*r;
for y=1:384:h
 for x=1:384:w
  rows=y:min(y+383,h);cols=x:min(x+383,w);
  a=max(1,y-2*reach):min(h,rows(end)+2*reach);
  b=max(1,x-2*reach):min(w,cols(end)+2*reach);
  ids=single(labels(a,b));lo=ids;lo(ids==0)=inf;
  window=ones(2*r+3);
  joint=jigsaw_auto.pixels.expand(ids,window)>jigsaw_auto.pixels.shrink(lo,window);
  rim=jigsaw_auto.pixels.expand(ids,ones(3))~=jigsaw_auto.pixels.shrink(ids,ones(3));
  band=joint & (ids==0 | jigsaw_auto.pixels.expand(rim,ones(2*r-1)));
  known=~band & ids>0;
  core=false(size(ids));core(rows-a(1)+1,cols-b(1)+1)=true;
  q=find(core & band);if isempty(q),continue,end
  [iy,ix]=ind2sub(size(ids),q);[hh,ww]=size(ids);
  pixels=reshape(jigsaw_auto.pixels.singlePixels(image(a,b,:)),[],c);
  total=zeros(numel(q),1,'single');acc=zeros(numel(q),c,'single');
  for angle=(0:7)*pi/8
   dy=round(sin(angle)*(1:reach));dx=round(cos(angle)*(1:reach));
   [i,u]=ray(known,iy,ix,dy,dx);
   [j,v]=ray(known,iy,ix,-dy,-dx);
   k=find(u>0 & v>0 & ids(i)~=ids(j));
   if isempty(k),continue,end
   left=pixels(i(k),:);right=pixels(j(k),:);
   span=single(u(k)+v(k));
   % Favor short paths with similar endpoints along the painted stroke.
   cost=mean((left-right).^2,2);
   weight=(1./span).^3./(.004+cost);
   value=left+(right-left).*(single(u(k))./span);
   total(k)=total(k)+weight;acc(k,:)=acc(k,:)+weight.*value;
  end
  % Diffuse reliable interior colors around curved tabs where a straight
  % ray cannot reach both sides. Blend lightly to suppress direction steps.
  sigma=max(1,.7*r);
  normMap=jigsaw_auto.pixels.gaussian(single(known),sigma,'FilterSize',4*r+1);
  for ch=1:c
   blurred=jigsaw_auto.pixels.gaussian(reshape(pixels(:,ch),hh,ww).*known,sigma,'FilterSize',4*r+1);
   fill=blurred(q)./max(eps('single'),normMap(q));
   support=normMap(q)>0;
   blend=.25*total+single(total==0);
   acc(:,ch)=acc(:,ch)+blend.*fill.*support;
  end
  total=total+blend.*support;
  ok=total>0;
  dst=iy(ok)+a(1)-1+h*(ix(ok)+b(1)-2);
  for ch=1:c
   value=acc(ok,ch)./total(ok);
   if isinteger(image),value=value*single(intmax(class(image)));end
   out(dst+(ch-1)*h*w)=value;
  end
 end
end
end

function [index,dist]=ray(mask,y,x,dy,dx)
[h,w]=size(mask);index=ones(size(y));dist=zeros(size(y));live=(1:numel(y))';
for t=1:numel(dx)
 yy=y(live)+dy(t);xx=x(live)+dx(t);
 inside=yy>=1 & yy<=h & xx>=1 & xx<=w;
 live=live(inside);p=yy(inside)+h*(xx(inside)-1);
 hit=mask(p);index(live(hit))=p(hit);dist(live(hit))=t;
 live=live(~hit);if isempty(live),break,end
end
end

function I=balance(I,labels,L)
% Estimate one exposure per piece from paired shoulder strips. Extrapolate
% local gradients to the shared boundary before estimating the log ratio.
h=size(I,1);p=h/size(L,1);ids=ceil(double(L)/4);
n=max(ids(:));E=cell(2,1);d=E;weights=E;
Y=log(.035+jigsaw_auto.pixels.singlePixels(jigsaw_auto.pixels.luminance(I)));
for dim=1:2
 [row,col]=find(ids(1:end-(dim==1),1:end-(dim==2))>0);
 row=row(:);col=col(:);index=sub2ind(size(L),row,col);
 a=ids(index);b=ids(index+size(L,1)^(dim-1));a=a(:);b=b(:);
 ok=b>0;a=a(ok);b=b(ok);row=row(ok);col=col(ok);
 if isempty(a),continue,end
 offset=[.09:.02:.29 .71:.02:.91];
 if dim==1
  boundary=p*row+h*floor((col-1+offset)*p);step=1;
 else
  boundary=1+floor((row-1+offset)*p)+h*(col*p-1);step=h;
 end
 r=max(2,round(p*.10));
 l1=boundary-(r-1)*step;r1=boundary+r*step;
 l2=l1-r*step;r2=r1+r*step;
 valid=labels(l1)==a & labels(l2)==a & labels(r1)==b & labels(r2)==b;
 delta=2*(Y(l1)-Y(r1))-(Y(l2)-Y(r2));
 delta(~valid)=NaN;
 med=median(delta,2,'omitnan');
 spread=median(abs(delta-med),2,'omitnan');
 use=sum(valid,2)>=9 & abs(med)<.4 & spread<.11;
 E{dim}=[a(use) b(use)];d{dim}=double(med(use));
 weights{dim}=double(1./(1+(spread(use)/.04).^2));
end
E=vertcat(E{:});d=vertcat(d{:});weights=vertcat(weights{:});
if isempty(E),return,end
m=size(E,1);D=sparse([(1:m)';(1:m)'],E(:),[ones(m,1);-ones(m,1)],m,n);
W=spdiags(weights,0,m,m);
gain=-(D'*W*D+.035*speye(n))\(D'*W*d);
gain=full([1;exp(max(-.25,min(.25,gain)))]);
for y=1:512:h
 rows=y:min(h,y+511);
 factor=single(gain(1+double(labels(rows,:))));
 I(rows,:,:)=min(single(1),jigsaw_auto.pixels.singlePixels(I(rows,:,:)).*factor).*castScale(I);
end
end

function s=castScale(I)
s=1;if isinteger(I),s=single(intmax(class(I)));end
end
