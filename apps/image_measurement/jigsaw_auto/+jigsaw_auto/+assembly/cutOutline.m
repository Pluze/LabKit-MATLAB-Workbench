function z = cutOutline(mask)
% Opposed normals require the same winding on every face. Return one
% open sequence of crossings without duplicating the closure point.
padded=jigsaw_auto.pixels.surround(jigsaw_auto.pixels.fill(mask,'holes'),[1 1]);
curve=contourc(double(padded),[.5 .5]);
if size(curve,2)~=curve(2,1)+1,error("jigsaw_auto:Mask","Use one connected outline per piece.");end
z=complex(curve(1,2:end)-1,curve(2,2:end)-1);
if sum(imag(conj(z(1:end-1)).*z(2:end)))<0,z=fliplr(z);end
z=z(1:end-1);
% A closed isoline has no intrinsic start. Anchor the arc samples to the
% bottom crossing nearest a vertical crop edge. Prefer left on a tie.
column = ceil(min(real(z)));
right = floor(max(real(z)));
if size(mask,2)+1-right<column
    column = right;
end
[~,start] = max(imag(z).*(real(z)==column));
z = circshift(z,1-start);
end
