function r=exampleBoard()
% Generate six shuffled tiles and pass them through the tabletop frame solver.
pitch=64;
[x,y]=meshgrid(linspace(0,1,3*pitch),linspace(0,1,2*pitch));
scene=cat(3,x,y,.5+.45*sin(6*x+4*y));
parts=mat2cell(scene,[pitch pitch],[pitch pitch pitch],3);
tiles=cell(1,6);
masks=tiles;
order=[4 1 6 3 5 2];
for k=1:6
    tiles{k}=jigsaw_auto.pixels.surround(parts{order(k)},[32 32],1);
    masks{k}=jigsaw_auto.pixels.surround(true(pitch),[32 32]);
end
[R.layout,~,R.contactCost,R.rimCost]=jigsaw_auto.assembly.fitFrame(tiles,masks, ...
    zeros(24,pitch),[2 3],1400,zeros(1,6),[],[]);
R.inspection=struct('tiles',{tiles},'masks',{masks});
[R.image,R.labels]=jigsaw_auto.reconstruction.composeLayout(R.layout,tiles,masks,[]);
r=jigsaw_auto.assembly.reviewBoard(R);
end
