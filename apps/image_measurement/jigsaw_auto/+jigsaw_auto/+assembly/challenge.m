function result=challenge(art,grid,seed,style)
% Solve shuffled pieces without access to their source order.
if ischar(art)||isstring(art),art=imread(art);end
validateattributes(grid,{'double'},{'size',[1 2],'integer','>=',2,'<=',8});
validateattributes(seed,{'double'},{'scalar','integer','nonnegative','<=',2^32-1});
if ismatrix(art),art=repmat(art,1,1,3);end
validateattributes(art,{'double','single','uint8','uint16'},{'nonempty','finite'});
if size(art,3)~=3,error("jigsaw_auto:Artwork","Choose a grayscale or RGB image.");end
if nargin==4 && style~="Squares"
    [images,masks,key,~]=jigsaw_auto.assembly.cutArtwork(art,grid,seed,style);
    result=jigsaw_auto.assembly.fragments(images,masks);
    result.key=key;
    result.score=jigsaw_auto.assembly.gradeFragments(result,key);
    result=jigsaw_auto.assembly.turnFragments(result,result.score.turns);
    return
end
stream=RandStream('mt19937ar','Seed',seed);
n=prod(grid);
order=randperm(stream,n);
turns=randi(stream,4,1,n)-1;
% Retain the full field of view. Bound the working resolution per edge.
pitch=2*max(16,min(96,floor(min(size(art,[1 2])./grid)/2)));
art=jigsaw_auto.pixels.resize(labkit.image.im2double(art),grid*pitch,'bilinear');
parts=mat2cell(art,repmat(pitch,1,grid(1)),repmat(pitch,1,grid(2)),3);
tiles=cell(1,n);
masks=tiles;
strips=zeros(4*n,pitch,3);
for k=1:n
    tile=rot90(parts{order(k)},turns(k));
    tiles{k}=jigsaw_auto.pixels.surround(tile,[pitch pitch]/2,1);
    masks{k}=jigsaw_auto.pixels.surround(true(pitch),[pitch pitch]/2);
    for side=1:4
        % Extrapolate half a pixel to the cut to compare continuous colors.
        strips(4*k-4+side,:,:)=1.5*tile(1,:,:)-.5*tile(2,:,:);
        tile=rot90(tile);
    end
end
A=reshape(strips,4*n,[]);
B=reshape(flip(strips,2),4*n,[]);
D=sqrt(max(0,sum(A.^2,2)+sum(B.^2,2)'-2*A*B')/size(A,2));
id=ceil((1:4*n)/4);
D(id==id')=inf;
R.contactCost=D;
R.rimCost=zeros(4*n,1);
layout=jigsaw_auto.assembly.searchFrame(D,R.rimCost,grid,1400);
layout=jigsaw_auto.assembly.polishFrame(layout,D,R.rimCost);
% Only the evaluator sees the answer. Orient the display after scoring.
truth=zeros(grid);
truth(order)=4*(0:n-1)+mod(-turns,4)+1;
score=jigsaw_auto.assembly.grade(layout,truth);
R.layout=jigsaw_auto.assembly.turnBoard(layout,score.turns);
R.inspection=struct('tiles',{tiles},'masks',{masks});
[R.image,R.labels]=jigsaw_auto.reconstruction.composeLayout(R.layout,tiles,masks,[]);
result=jigsaw_auto.assembly.reviewBoard(R);
result.truth=truth;
result.score=score;
end
