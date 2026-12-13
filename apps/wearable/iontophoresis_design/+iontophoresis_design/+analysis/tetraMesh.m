function m=tetraMesh(ny,nx,nz,h,dz)
% Average the P1 element contributions from the four body diagonals.
% Each split uses six equal-volume tetrahedra. A fixed diagonal would
% overweight two opposite corners even when the electrodes are symmetric.
sz=[ny nx nz];
nodes=reshape(1:prod(sz+1),sz+1);
base=nodes(1:end-1,1:end-1,1:end-1);
stride=[1 ny+1 (ny+1)*(nx+1)];
lengths=[h h dz];
edge=zeros(numel(nodes),3);
% Each axis edge receives one fourth of the cell's directional stiffness.
for dim=1:3
    other=stride([1:dim-1 dim+1:3]);
    for shift=[0 other sum(other)]
        id=base(:)+shift;
        edge(id,dim)=edge(id,dim)+prod(lengths)/(4*lengths(dim)^2);
    end
end
weights=ones(1,8)/8;
[left,dim,g]=find(edge);
m.left=left;
m.right=left+reshape(stride(dim),[],1);
m.g=g;
corners=dec2bin(0:7,3)-'0';
m.offset=fliplr(corners)*stride';
m.base=base(:);
m.weights=weights;
m.size=sz;
m.n=numel(nodes);
m.volume=prod(lengths);
m.mass=zeros(m.n,1);
for k=1:8
    id=m.base+m.offset(k);
    m.mass(id)=m.mass(id)+weights(k)*m.volume;
end
end
