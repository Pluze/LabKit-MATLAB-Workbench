function [pads,summary,catalog] = readLayout(path,checkpoint)
% Extract connected planar conducting regions independently of drawing layers.
if nargin<2
    checkpoint=@() [];
end
raw = readlines(path,EmptyLineRule="read");
lines = strip(raw);
while ~isempty(lines) && lines(end)==""
    lines(end)=[];
end
require(mod(numel(lines),2)==0,"Incomplete ASCII DXF group pair.");
c = str2double(lines(1:2:end));
v = lines(2:2:end);
require(all(isfinite(c) & c==fix(c)),"Expected an ASCII DXF.");
unit = find(c==9 & v=="$INSUNITS",1);
scale = 1;
if ~isempty(unit)
    factors = [1 25.4 304.8 1609344 1 10 1000 1e6 2.54e-5 0.0254 ...
        914.4 1e-7 1e-6 1e-3 100 1e4 1e5 1e12 1.495978707e14 9.46073e18 3.08568e19 ...
        1200000/3937 100000/3937 3600000/3937 6336000000/3937];
    u = str2double(v(unit+1));
    require(u>=0 && u<numel(factors) && u==fix(u),"Unknown DXF length unit.");
    scale = factors(1+u);
end
section = find(c(1:end-1)==0 & v(1:end-1)=="SECTION" & c(2:end)==2 & v(2:end)=="ENTITIES");
require(isscalar(section),"Expected one ENTITIES section.");
last = find(c==0 & v=="ENDSEC" & (1:numel(c))'>section,1);
require(~isempty(last),"Unterminated ENTITIES section.");
starts = find(c==0 & (1:numel(c))'>section & (1:numel(c))'<=last);
[paths,closed,skipped,layers]=decode(checkpoint,starts,strings(1,0),c,v,raw,scale,"0");
require(~isempty(paths),"No planar outlines found. Convert proxy geometry into planar curves.");
verts = vertcat(paths{:});
tol = max(64*eps(max(abs(verts),[],"all")),1e-9*max(max(verts)-min(verts)));
for k=1:numel(paths)
    closed(k)=closed(k) || norm(paths{k}(1,:)-paths{k}(end,:))<=tol;
end
[shapes,openCount,omitted]=outlines(checkpoint,paths,closed,tol);
require(~isempty(shapes),"No simple bounded region found. Check for zero-area or crossing contours.");
[parent,areas,boxes]=hierarchy(checkpoint,shapes);
[~,order]=sort(areas);
solid=shapes;
for k=order
    checkpoint();
    children=find(parent==k);
    if ~isempty(children)
        solid(k)=subtract(shapes(k),mergeShapes(checkpoint,solid(children)));
    end
end
merged=mergeShapes(checkpoint,solid(parent==0));
parts=regions(merged);
% Rank by the first intersecting original contour, ignoring disjoint boxes.
rank=zeros(size(parts));
for k=1:numel(parts)
    checkpoint();
    [bx,by]=boundingbox(parts(k));
    candidates=find(boxes(:,1)<=bx(2) & boxes(:,2)>=bx(1) & boxes(:,3)<=by(2) & boxes(:,4)>=by(1));
    for j=candidates.'
        if overlaps(parts(k),shapes(j)), rank(k)=j; break, end
    end
end
[~,order]=sort(rank,"ascend");
pads=reshape(struct("role",repmat({"Unassigned"},size(parts)), ...
    "shape",num2cell(parts(order))),1,[]);
summary=compose("%d connected regions · %d unused open paths",numel(pads),openCount);
if omitted>0
    summary=summary+compose(" · %d degenerate/unresolved contours omitted",omitted);
end
catalog=struct("layer",{},"level",{},"region",{},"parent",{},"role",{},"shape",{});
if nargout>=3
    names=unique(layers,"stable");
    entries=cell(size(names));
    for j=1:numel(names)
        whichLayer=layers==names(j);
        if all(whichLayer)
            local=shapes;
            parents=parent;
        else
            local=outlines(checkpoint,paths(whichLayer),closed(whichLayer),tol);
            [parents,~]=hierarchy(checkpoint,local);
        end
        count=numel(local);
        entries{j}=repmat(struct("layer",names(j),"level",1,"region",0,"parent",0, ...
            "role","Unassigned","shape",polyshape()),1,count);
        for k=1:count
            checkpoint();
            ancestor=parents(k);
            depth=1;
            while ancestor~=0
                depth=depth+1;
                ancestor=parents(ancestor);
            end
            shape=local(k);
            children=find(parents==k);
            if ~isempty(children)
                shape=subtract(shape,mergeShapes(checkpoint,local(children)));
            end
            entries{j}(k).region=k;
            entries{j}(k).parent=parents(k);
            entries{j}(k).level=depth;
            entries{j}(k).shape=shape;
        end
        entries{j}=entries{j}(arrayfun(@(e) area(e.shape)>0,entries{j}));
    end
    catalog=[entries{:}];
end
if any(skipped~="")
    summary=summary+" · Skipped "+join(unique(skipped(skipped~="")),", ");
end

end

function [shapes,openCount,omitted]=outlines(checkpoint,paths,closed,tol)
[loops,openCount]=stitch(checkpoint,paths,closed,tol);
parts=cell(size(loops));
omitted=0;
for k=1:numel(loops)
    checkpoint();
    xy=loops{k};
    if norm(xy(end,:)-xy(1,:))<=tol
        xy(end,:)=[];
    end
    xy=xy([true;any(diff(xy)~=0,2)],:);
    if size(xy,1)<3 || rank(xy-xy(1,:))<2
        omitted=omitted+1;
        continue
    end
    shape=polyshape(xy,Simplify=false,KeepCollinearPoints=true);
    if issimplified(shape) && shape.NumRegions==1 && area(shape)>0
        parts{k}=shape;
    else
        % A crossing or retraced path can contain several bounded faces.
        faces=stitch(checkpoint,{[xy;xy(1,:)]},false,tol);
        bounded=cellfun(@(q) polyshape(q,KeepCollinearPoints=true),faces,UniformOutput=false);
        if isempty(bounded)
            omitted=omitted+1;
        else
            parts{k}=[bounded{:}];
        end
    end
end
parts=parts(~cellfun(@isempty,parts));
shapes=[parts{:}];
end

function combined=mergeShapes(checkpoint,shapes)
while numel(shapes)>1
    next=shapes(1:2:end);
    for k=1:floor(numel(shapes)/2)
        checkpoint();
        next(k)=union(shapes(2*k-1),shapes(2*k));
    end
    shapes=next;
end
combined=shapes(1);
end

function [parent,areas,boxes]=hierarchy(checkpoint,shapes)
boxes=zeros(numel(shapes),4);
for k=1:numel(shapes)
    checkpoint();
    [bx,by]=boundingbox(shapes(k));
    boxes(k,:)=[bx by];
end
areas=arrayfun(@area,shapes);
parent=zeros(size(shapes));
for k=1:numel(shapes)
    checkpoint();
    box=boxes(k,:);
    candidates=find(areas(:)>areas(k) & boxes(:,1)<=box(1) & boxes(:,2)>=box(2) ...
        & boxes(:,3)<=box(3) & boxes(:,4)>=box(4));
    inside=arrayfun(@(j) area(subtract(shapes(k),shapes(j)))==0,candidates);
    owners=candidates(inside);
    if ~isempty(owners)
        [~,j]=min(areas(owners));
        parent(k)=owners(j);
    end
end
end

function [paths,closed,skipped,layers]=decode(checkpoint,starts,stack,c,v,raw,scale,inheritedLayer)
paths = cell(1,numel(starts)-1);
closed = false(size(paths));
flags=cell(size(paths));
children=cell(size(paths));
layerNames=cell(size(paths));
skipped = strings(size(paths));
k=1;
while k<numel(starts)
    checkpoint();
    id = k;
    ii = starts(k)+1:starts(k+1)-1;
    g = c(ii);
    n = str2double(v(ii));
    kind = v(starts(k));
    k = k+1;
    if any(n(g==67)==1)
        continue
    end
    name=v(ii(g==8));
    if isempty(name) || name=="0"
        name=inheritedLayer;
    end
    layerNames{id}=name;
    if kind=="INSERT"
        name=string(v(ii(g==2)));
        require(isscalar(name) && ~any(strcmpi(stack,name)) && numel(stack)<64,"Recursive or invalid block reference.");
        blocks=find(c==0 & v=="BLOCK");
        match=[];
        for j=1:numel(blocks)
            stop=find(c(blocks(j)+1:end)==0,1)+blocks(j);
            tags=blocks(j)+1:stop-1;
            if any(strcmpi(v(tags(c(tags)==2)),name))
                match=blocks(j);
                break
            end
        end
        require(~isempty(match),"External or missing block definition.");
        lastBlock=find(c==0 & v=="ENDBLK" & (1:numel(c))'>match,1);
        entities=find(c==0 & (1:numel(c))'>match & (1:numel(c))'<=lastBlock);
        baseIdx=match+1:entities(1)-1;
        base=pair(c(baseIdx),str2double(v(baseIdx)),10)*scale;
        [items,blockClosed,children{id},blockLayers]=decode(checkpoint,entities,[stack,name],c,v,raw,scale,layerNames{id});
        origin=pair(g,n,10)*scale;
        require(all(n(ismember(g,[30 210 220]))==0) && all(n(g==230)==1),"Use planar block references.");
        degrees=optional(g,n,50,0);
        rotation=[cosd(degrees) sind(degrees);-sind(degrees) cosd(degrees)];
        sizeXY=[optional(g,n,41,1) optional(g,n,42,1)];
        nr=optional(g,n,71,1);
        nc=optional(g,n,70,1);
        require(all([nr nc]>=1) && all(fix([nr nc])==[nr nc]) && all(sizeXY~=0),"Invalid block scale or array.");
        sets=cell(1,nr*nc);
        for row=1:nr
            for col=1:nc
                offset=scale*[(col-1)*optional(g,n,44,0) (row-1)*optional(g,n,45,0)];
                sets{(row-1)*nc+col}=cellfun(@(xy) ((xy-base).*sizeXY+offset)*rotation+origin, ...
                    items,UniformOutput=false);
            end
        end
        paths{id}=[sets{:}];
        flags{id}=repmat(blockClosed,1,nr*nc);
        layerNames{id}=repmat(blockLayers,1,nr*nc);
        continue
    end
    if kind=="HATCH"
        require(all(n(ismember(g,[30 210 220]))==0) && all(n(g==230)==1),"Use planar hatches.");
        [parts,isClosed]=hatchCurves(g,n);
        paths{id}=cellfun(@(xy) xy*scale,parts,UniformOutput=false);
        flags{id}=isClosed;
        continue
    end
    if kind=="REGION"
        boundaries = iontophoresis_design.sourceFiles.regionEdges(g,raw(2*ii),c,v);
        paths{id}=cellfun(@(xy) xy*scale,boundaries,UniformOutput=false);
        continue
    end
    switch kind
        case {"LINE","ARC","CIRCLE","ELLIPSE","POLYLINE","LWPOLYLINE","SPLINE"}
            require(all(n(ismember(g,[30 31 38 39 210 220]))==0) && all(n(g==230)==1), ...
                "Project the drawing onto the XY plane before importing.");
        otherwise
            skipped(id)=kind;
            continue
    end
    switch kind
        case "LINE"
            xy = [pair(g,n,10);pair(g,n,11)];
        case {"ARC","CIRCLE","ELLIPSE"}
            centre = pair(g,n,10);
            if kind=="ELLIPSE"
                major = pair(g,n,11);
                minor = [-major(2) major(1)]*scalar(g,n,40);
                first = scalar(g,n,41);
                sweep = scalar(g,n,42)-first;
            else
                radius = scalar(g,n,40);
                require(radius>0,"Invalid circle or arc radius.");
                major = [radius 0];
                minor = [0 radius];
                first=0;
                sweep=2*pi;
                if kind=="ARC"
                    first = deg2rad(scalar(g,n,50));
                    sweep = deg2rad(scalar(g,n,51))-first;
                end
            end
            if sweep<=0
                sweep=sweep+2*pi;
            end
            closed(id)=abs(sweep-2*pi)<1e-10;
            a = linspace(first,first+sweep,max(2,ceil(256*sweep/(2*pi))+1))';
            xy = centre+cos(a)*major+sin(a)*minor;
        case "SPLINE"
            xy = splineCurve(g,n);
            closed(id) = bitand(scalar(g,n,70),3)>0;
        otherwise
            flag = n(g==70);
            if isempty(flag)
                flag=0;
            end
            require(isscalar(flag) && bitand(flag,126)==0,"Only planar polylines are supported.");
            closed(id)=bitand(flag,1)>0;
            if kind=="POLYLINE"
                first=k;
                while k<numel(starts) && v(starts(k))=="VERTEX"
                    k=k+1;
                end
                require(k<numel(starts) && v(starts(k))=="SEQEND","Unterminated POLYLINE.");
                records=starts(first:k);
                vertices=zeros(k-first,2);
                bulge=zeros(k-first,1);
                for j=1:size(vertices,1)
                    ii=records(j)+1:records(j+1)-1;
                    vg=c(ii);
                    vn=str2double(v(ii));
                    require(all(vn(vg==30)==0),"Nonplanar polyline.");
                    vertices(j,:)=pair(vg,vn,10);
                    if any(vg==42)
                        bulge(j)=scalar(vg,vn,42);
                    end
                end
                k=k+1;
            else
                ix=find(g==10);
                require(numel(ix)==scalar(g,n,90),"Invalid polyline vertex count.");
                vertices=[n(ix),n(g==20)];
                bulge=zeros(size(ix));
                for j=find(g==42)'
                    vertex=find(ix<j,1,"last");
                    require(~isempty(vertex),"Invalid polyline bulge.");
                    bulge(vertex)=n(j);
                end
            end
            xy=polyline(vertices,bulge,closed(id));
    end
    require(size(xy,1)>=2 && all(isfinite(xy),"all"),"Invalid curve coordinates.");
    paths{id}=scale*xy;
end
valid = ~cellfun(@isempty,paths);
paths = paths(valid);
closed = closed(valid);
flags=flags(valid);
layerNames=layerNames(valid);
for j=1:numel(paths)
    if ~iscell(paths{j})
        paths{j}=paths(j);
    end
    if isscalar(layerNames{j})
        layerNames{j}=repmat(layerNames{j},1,numel(paths{j}));
    end
    if isempty(flags{j})
        flags{j}=repmat(closed(j),1,numel(paths{j}));
    end
end
closed=[flags{:}];
layers=[layerNames{:}];
paths=[paths{:}];
skipped=[skipped,children{:}];
end

function [loops,unused] = stitch(checkpoint,paths,closed,tol)
loops=paths(closed);
order=find(closed);
open=find(~closed);
unused=0;
if isempty(open)
    return
end
% Split open paths at all crossings and shared endpoints, then trace each
% bounded face counter-clockwise. Graph bridges cannot enclose area.
starts=cellfun(@(p) p(1:end-1,:),paths(open),UniformOutput=false);
ends=cellfun(@(p) p(2:end,:),paths(open),UniformOutput=false);
owner=repelem(open,cellfun(@(p) size(p,1),starts))';
a=vertcat(starts{:});
b=vertcat(ends{:});
keep=vecnorm(b-a,2,2)>tol;
a=a(keep,:);
b=b(keep,:);
owner=owner(keep);
delta=b-a;
n=size(a,1);
pieces=cell(n,1);
for i=1:n
    checkpoint();
    near=find(all(max(a,b)>=min(a(i,:),b(i,:))-tol & min(a,b)<=max(a(i,:),b(i,:))+tol,2));
    d=delta(i,:);
    len=norm(d);
    q=a(near,:)-a(i,:);
    other=delta(near,:);
    det=d(1)*other(:,2)-d(2)*other(:,1);
    parallel=abs(det)<=tol*(len+vecnorm(other,2,2));
    collinear=parallel & abs(q(:,1)*d(2)-q(:,2)*d(1))<=tol*len;
    proj=[q(collinear,:);q(collinear,:)+other(collinear,:)]*d'/len^2;
    q=q(~parallel,:);
    other=other(~parallel,:);
    det=det(~parallel);
    t=(q(:,1).*other(:,2)-q(:,2).*other(:,1))./det;
    u=(q(:,1)*d(2)-q(:,2)*d(1))./det;
    hits=[proj;t(u>=0 & u<=1)];
    ts=unique([0;hits(hits>0 & hits<1);1]);
    pts=a(i,:)+ts.*d;
    pieces{i}=[pts(1:end-1,:),pts(2:end,:),repmat(owner(i),numel(ts)-1,1)];
end
if isempty(pieces)
    return
end
pieces=vertcat(pieces{:});
[xy,~,idx]=uniquetol([pieces(:,1:2);pieces(:,3:4)],max(tol,eps),ByRows=true,DataScale=1);
pairs=reshape(idx,[],2);
[pairs,first]=unique(sort(pairs,2),"rows");
owner=pieces(first,5);
keep=pairs(:,1)~=pairs(:,2);
G=graph(pairs(keep,1),pairs(keep,2),owner(keep),size(xy,1));
if numedges(G)==0
    return
end
blocks=biconncomp(G);
sizes=accumarray(blocks(:),1);
bridge=sizes(blocks)==1;
unused=numel(unique(G.Edges.Weight(bridge)));
e=G.Edges.EndNodes(~bridge,:);
if isempty(e)
    return
end
source=G.Edges.Weight(~bridge);
m=size(e,1);
src=[e(:,1);e(:,2)];
dst=[e(:,2);e(:,1)];
v=xy(dst,:)-xy(src,:);
[~,sorted]=sortrows([src atan2(v(:,2),v(:,1))]);
groups=accumarray(src(sorted),sorted,[],@(ids) {ids});
next=zeros(2*m,1);
for i=1:numel(groups)
    outgoing=groups{i};
    if ~isempty(outgoing)
        % accumarray does not promise order within each group.
        [~,indices]=sort(atan2(v(outgoing,2),v(outgoing,1)));
        outgoing=outgoing(indices);
        incoming=mod(outgoing-1+m,2*m)+1;
        next(incoming)=outgoing([end 1:end-1]);
    end
end
visited=false(2*m,1);
faces=cell(2*m,1);
rank=zeros(2*m,1);
walk=zeros(2*m,1);
count=0;
for i=1:2*m
    checkpoint();
    edge=i;
    length=0;
    while ~visited(edge)
        length=length+1;
        walk(length)=edge;
        visited(edge)=true;
        edge=next(edge);
    end
    if length<3
        continue
    end
    chain=walk(1:length);
    polygon=xy(src(chain),:);
    local=polygon-polygon(1,:);
    shifted=local([2:end 1],:);
    if sum(local(:,1).*shifted(:,2)-local(:,2).*shifted(:,1))>tol^2
        count=count+1;
        faces{count}=polygon;
        rank(count)=min(source(mod(chain-1,m)+1));
    end
end
loops=[loops,faces(1:count)'];
[~,indices]=sort([order,rank(1:count)']);
loops=loops(indices);
end

function xy=polyline(v,b,closed)
require(size(v,1)>=2,"Polyline needs at least two vertices.");
if closed
    v=[v;v(1,:)];
end
segments=cell(size(v,1),1);
for j=1:size(v,1)-1
    delta=v(j+1,:)-v(j,:);
    if b(j)==0
        segments{j}=v(j,:);
    else
        centre=(v(j,:)+v(j+1,:))/2+[-delta(2) delta(1)]*(1-b(j)^2)/(4*b(j));
        sweep=4*atan(b(j));
        t=linspace(0,sweep,1+max(2,ceil(abs(sweep)*256/(2*pi))))';
        t=t(1:end-1)+atan2(v(j,2)-centre(2),v(j,1)-centre(1));
        segments{j}=centre+norm(v(j,:)-centre)*[cos(t) sin(t)];
    end
end
segments{end}=v(end,:);
xy=vertcat(segments{:});
end

function xy=splineCurve(g,n)
degree=scalar(g,n,71);
knots=n(g==40);
x=n(g==10);
y=n(g==20);
w=n(g==41);
if isempty(w)
    w=ones(size(x));
end
require(degree>=1 && degree<numel(x) && numel(knots)==numel(x)+degree+1 && ...
    issorted(knots) && numel(y)==numel(x) && numel(w)==numel(x) && all(w>0), ...
    "Export a spline with valid planar control points, knots and positive weights.");
ctrl=[x.*w y.*w w];
spans=find(diff(knots)>0);
spans=spans(spans>degree & spans<=numel(x));
pieces=cell(size(spans));
for j=1:numel(spans)
    i=spans(j);
    ts=linspace(knots(i),knots(i+1),65);
    if j<numel(spans)
        ts(end)=[];
    end
    points=zeros(numel(ts),2);
    for k=1:numel(ts)
        d=ctrl(i-degree:i,:);
        for level=1:degree
            for m=degree:-1:level
                a=(ts(k)-knots(i-degree+m))/(knots(i+1+m-level)-knots(i-degree+m));
                d(m+1,:)=(1-a)*d(m,:)+a*d(m+1,:);
            end
        end
        points(k,:)=d(end,1:2)/d(end,3);
    end
    pieces{j}=points;
end
xy=vertcat(pieces{:});
end

function xy=pair(g,n,key)
xy=[scalar(g,n,key) scalar(g,n,key+10)];
end

function result=scalar(code,values,key)
result=values(code==key);
require(isscalar(result) && isfinite(result),"Missing or invalid numeric entity property.");
end

function require(condition,message)
if ~condition
    error("iontophoresis:DXF","%s",message);
end
end

function [parts,closed]=hatchCurves(g,n)
starts=find(g==92);
require(~isempty(starts),"Hatch has no boundary paths.");
parts=cell(1,numel(starts));
flags=cell(size(parts));
for j=1:numel(starts)
    stop=numel(g);
    if j<numel(starts)
        stop=starts(j+1)-1;
    end
    i=starts(j);
    tags=g(i:stop);
    vals=n(i:stop);
    idx=find(tags==97,1,"last");
    if ~isempty(idx)
        tags=tags(1:idx-1);
        vals=vals(1:idx-1);
    end
    if bitand(vals(1),2)
        vertices=find(tags==10);
        count=scalar(tags,vals,93);
        require(numel(vertices)==count && optional(tags,vals,73,0)==1,"Unclosed hatch polyline.");
        bulges=zeros(count,1);
        for k=find(tags==42)'
            q=find(vertices<k,1,"last");
            bulges(q)=vals(k);
        end
        parts{j}={polyline([vals(vertices),vals(tags==20)],bulges,true)};
        flags{j}=true;
    else
        start=find(tags==72);
        many=cell(1,numel(start));
        for k=1:numel(start)
            last=numel(tags);
            if k<numel(start)
                last=start(k+1)-1;
            end
            q=start(k):last;
            c=tags(q);
            v=vals(q);
            switch v(1)
                case 1
                    xy=[pair(c,v,10);pair(c,v,11)];
                case {2,3}
                    origin=pair(c,v,10);
                    if v(1)==2
                        major=[scalar(c,v,40) 0];
                        minor=[0 major(1)];
                    else
                        major=pair(c,v,11);
                        minor=[-major(2) major(1)]*scalar(c,v,40);
                    end
                    first=scalar(c,v,50);
                    sweep=mod(scalar(c,v,51)-first,360);
                    if sweep==0
                        sweep=360;
                    end
                    t=linspace(first,first+sweep,max(2,1+ceil(256*sweep/360)))';
                    if v(1)==3
                        t=atan2d(sind(t)*norm(major),cosd(t)*norm(minor));
                    end
                    xy=origin+cosd(t)*major+sind(t)*minor;
                    if scalar(c,v,73)==0
                        % A clockwise hatch edge stores angles reflected about
                        % the major axis and swaps the traversal endpoints.
                        xy=flipud(origin+cosd(t)*major-sind(t)*minor);
                    end
                case 4
                    c(c==42)=41;
                    c(c==94)=71;
                    xy=splineCurve(c,v);
                otherwise
                    error("iontophoresis:DXF","Unsupported hatch boundary curve.");
            end
            many{k}=xy;
        end
        parts{j}=many;
        flags{j}=false(size(many));
    end
end
parts=[parts{:}];
closed=[flags{:}];
end

function x=optional(g,n,key,default)
x=default;
if any(g==key)
    x=scalar(g,n,key);
end
end
