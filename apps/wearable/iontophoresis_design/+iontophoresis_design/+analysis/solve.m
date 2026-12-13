function result = solve(pads,p,progress)
% Steady bulk conduction under ideal equipotential contacts.
if nargin<3, progress=[]; end
report(0,"Checking inputs");
limits = iontophoresis_design.analysis.designLimits();
bulk=isfield(p,"conductivity");
if ~isstruct(p) || ~isscalar(p) || ~all(isfield(p,["drive","current","density","duration"]))
    error("iontophoresis:Parameters","Missing model inputs. Check the drive, duration and grid.");
end
p.drive = string(p.drive);

if ~isscalar(p.drive) || ~ismember(p.drive,["Total current","Mean anode density"])
    error("iontophoresis:Parameters","Select Total current or Mean anode density as the drive.");
end
for id = ["current","density","duration"]
    value = p.(id);
    if ~isa(value,"double") || ~isreal(value) || ~isscalar(value) || ~isfinite(value) || ...
            value<0
        error("iontophoresis:Parameters","%s must be a finite nonnegative number.",id);
    end
end
maxVoltage = Inf;
if isfield(p,"maxVoltage") && strlength(strtrim(string(p.maxVoltage)))>0
    maxVoltage = str2double(string(p.maxVoltage));
    if ~isscalar(maxVoltage) || ~isreal(maxVoltage) || ~isfinite(maxVoltage) || maxVoltage<0
        error("iontophoresis:Parameters","Max voltage must be blank or a finite nonnegative voltage.");
    end
end
roles = string({pads.role});
if any(~ismember(roles,["ANODE","CATHODE"])) || ~all(ismember(["ANODE","CATHODE"],roles))
    error("iontophoresis:Terminals","Assign at least one region to each terminal before solving.");
end
for k=2:numel(pads)
    if any(overlaps(pads(k).shape,[pads(1:k-1).shape]))
        error("iontophoresis:Overlap","Electrodes overlap. Edit their positions on the board.");
    end
end
report(5,"Measuring electrode gaps");
geometry = iontophoresis_design.analysis.measurePads(pads);
if any(geometry.gap<=0)
    error("iontophoresis:Touching","Opposite-polarity pads must have a positive edge gap.");
end
anodeAreaCM2 = sum(geometry.area(string({pads.role})=="ANODE"))/100;
totalMA = p.current;
if p.drive=="Mean anode density"
    totalMA = p.density*anodeAreaCM2;
end

vertices = vertcat(pads.shape);
points = vertcat(vertices.Vertices);
lo = min(points,[],1);
hi = max(points,[],1);
span = max(hi-lo);
% Fixed lateral buffer is one quarter of the longest layout dimension per side.
if bulk
    if ~isscalar(p.conductivity) || ~isfinite(p.conductivity) || p.conductivity<=0
        error("iontophoresis:Parameters","Enter a positive tissue conductivity (S/m).");
    end
    thickness=10; % Reconstruction depth, includes the published 3 and 5 mm observations.
    material=p.conductivity;
    names="Bulk skin";
else
targets=iontophoresis_design.analysis.skinTargets();
target=targets(1);
if isfield(p,"target")
    idx=find(string({targets.title})==p.target);
    if ~isscalar(idx)
        error("iontophoresis:Parameters","Select a published tissue target.");
    end
    target=targets(idx);
end
thickness=target.thickness;
material=target.sigma;
names=target.layers;
end
meshCenter=[0 0];
if isfield(p,"stepMM")
    step=p.stepMM;
    plan=iontophoresis_design.analysis.meshPlan(pads,p,thickness);
    dims=plan.dims;
    origin=plan.origin;
    if bulk
        % Classify contacts locally. Only the returned axes use DXF coordinates.
        meshCenter=(hi+lo)/2;
        origin=-dims*step/2;
        for k=1:numel(pads)
            localShape=translate(pads(k).shape,-meshCenter);
            localShape.Vertices=iontophoresis_design.analysis.meshCoordinate(localShape.Vertices);
            pads(k).shape=localShape;
        end
    end
    counts=plan.counts;
elseif isfield(p,"mesh") && isscalar(string(p.mesh)) && ismember(string(p.mesh),limits.meshes)
    % Archived grid-count studies retain their original XY and Z meshes.
    cells=str2double(p.mesh);
    step=1.5*span/cells;
    dims=ceil((hi-lo+span/2)/step);
    origin=(lo+hi-dims*step)/2;
    counts=min(max(ceil(cells/24),ceil(thickness/step)),cells);
else
    error("iontophoresis:Parameters","Choose an XY grid step in mm.");
end
x = origin(1)+((1:dims(1))-0.5)*step;
y = origin(2)+((1:dims(2))-0.5)*step;
[X,Y] = meshgrid(x,y);
contactId = zeros(size(X));
coverage = zeros(size(X));
if bulk
    parts=sparse((numel(y)+1)*(numel(x)+1),numel(X));
else
    subcells=8;
    offset=(((1:subcells)-0.5)/subcells-0.5)*step;
end
lastPercent=-1;
subgridHoles=0;
contactAreaMM2=zeros(numel(pads),1);
for k=1:numel(pads)
    percent=10+floor(15*(k-1)/numel(pads));
    if percent~=lastPercent
        report(percent,"Mapping electrode contacts");
        lastPercent=percent;
    end
    shape = pads(k).shape;
    [xb,yb] = boundingbox(shape);
    near = X>=xb(1)-step/2 & X<=xb(2)+step/2 & Y>=yb(1)-step/2 & Y<=yb(2)+step/2;
    xs = X(near);
    ys = Y(near);
    if bulk
        overlap=iontophoresis_design.analysis.contactOverlap(shape,x,y,step);
        parts=parts+overlap;
        fraction=reshape(full(sum(overlap,1))/4,size(X));
    else
        hits = zeros(size(xs));
        for dx=offset
            for dy=offset
                hits = hits+isinterior(shape,xs+dx,ys+dy);
            end
        end
        fraction = zeros(size(X));
        fraction(near) = hits/subcells^2;
    end
    % Preserve the warning whenever no empty face resolves a hole.
    emptyFaces=fraction(near)==0;
    voids = holes(shape);
    exactFaces=false(size(xs));
    for j=1:numel(voids)
        [hx,hy]=boundingbox(voids(j));
        candidate=xs>=hx(1)-step/2 & xs<=hx(2)+step/2 & ...
            ys>=hy(1)-step/2 & ys<=hy(2)+step/2;
        empty=candidate & emptyFaces;
        if ~any(empty) || ~any(isinterior(voids(j),xs(empty),ys(empty)))
            exactFaces=exactFaces | candidate;
            subgridHoles=subgridHoles+1;
        end
    end
    if ~bulk
        indices=find(near);
        for face=reshape(find(exactFaces),1,[])
            cellShape=polyshape(xs(face)+step*[-.5 .5 .5 -.5],ys(face)+step*[-.5 -.5 .5 .5]);
            fraction(indices(face))=min(1,area(intersect(shape,cellShape))/step^2);
        end
    end
    contactAreaMM2(k)=sum(fraction,"all")*step^2;
    inside = fraction>0;
    if sum(fraction,"all")<4 || any(contactId(inside)>0)
        error("iontophoresis:Resolution","Footprints unresolved on this grid. Refine the grid or check pad spacing.");
    end
    contactId(inside)=k;
    coverage(inside)=fraction(inside);
end
report(25,"Building tissue mesh");
layer = repelem(1:numel(thickness),counts);
dz = repelem(thickness./counts,counts)*1e-3;
edges = [0 cumsum(dz)]*1000;
ny = numel(y);
nx = numel(x);
h = step*1e-3;
plane = kron(speye(nx),chain(ny))+kron(chain(nx),speye(ny));
surface = find(contactId>0);
positive = ismember(contactId(surface),find(string({pads.role})=="ANODE"));
withDrugSource=bulk && isfield(p,"gelThicknessMM");
if bulk
    report(30,"Building tetrahedral tissue mesh");
    mesh=iontophoresis_design.analysis.tetraMesh(ny,nx,numel(dz),h,dz(1));
    report(40,"Solving tetrahedral tissue potentials");
    [result,nodalPotential,anodeSource]=iontophoresis_design.analysis.tetraConduction( ...
        mesh,pads,material,h,dz(1),totalMA,maxVoltage,parts,contactId,withDrugSource);
    result.target="Bulk skin";
else
layered = conduction(material(layer),~target.uniform,30,"Layered");
uniform = conduction(repmat(limits.conductivity,size(layer)),target.uniform,62,"Uniform");
report(95,"Computing field outputs");
if target.uniform
    result = uniform;
    material(:)=limits.conductivity;
    names(:)="Uniform tissue";
else
    result = layered;
end
result.reference = struct("resistanceOhm",uniform.resistanceOhm,"padMA",uniform.padMA);
result.stratified = struct("resistanceOhm",layered.resistanceOhm,"padMA",layered.padMA);
result.target = target.title;
end
result.x = x+meshCenter(1);
result.y = y+meshCenter(2);
result.step = step;
result.span = span;
result.zEdges = edges;
result.anatomy = iontophoresis_design.analysis.skinAnatomy(edges);
result.sliceDepth = (edges(1:end-1)+edges(2:end))/2;
result.layers = names(layer);
result.sigma = material(layer);
result.geometry = geometry;
result.subgridHoles = subgridHoles;
result.contactAreaMM2 = contactAreaMM2;
result.requestedMA = totalMA;
result.maxVoltage = maxVoltage;
result.totalMA = sum(result.padMA(roles=="ANODE"));
result.duration = p.duration;
result.meanDensity = result.totalMA/anodeAreaCM2;
result.charge = max(result.normal,0)*p.duration;
if ~isfinite(result.meanDensity) || any(~isfinite(result.charge),"all") || ...
        any(~isfinite(result.field),"all") || any(~isfinite(result.potential),"all") || ...
        any(~isfinite(result.padMA))
    error("iontophoresis:NumericRange","This scenario exceeds floating-point range. Reduce the drive or duration.");
end

if withDrugSource
    report(60,"Preparing carbachol transport");
    if isfield(p,"collectionStartMin"), result.collectionStartMin=p.collectionStartMin; end
    result.gelAfterPulse="Keep on skin";
    if isfield(p,"gelAfterPulse")
        result.gelAfterPulse=string(p.gelAfterPulse);
        if ~isscalar(result.gelAfterPulse) || ~ismember(result.gelAfterPulse,["Keep on skin","Remove"])
            error("iontophoresis:GelAfterPulse","Choose Keep on skin or Remove for the gel after the pulse.");
        end
    end
    anodeContact=coverage.*ismember(contactId,find(roles=="ANODE"));
    % Passive exchange uses the same donor overlap in both directions.
    faceAreas=full(sum(parts,1))';
    faceAreas(faceAreas==0)=1;
    mesh.areaShare=parts*spdiags(1./faceAreas,0,nx*ny,nx*ny);
    result.sweat=iontophoresis_design.analysis.transportSweat(result,mesh,nodalPotential, ...
        anodeContact,anodeSource,p.gelThicknessMM,p.gelConcentrationWtPct,p.collectionMin,@report);
end

    function report(percent,stage)
        if ~isempty(progress), progress(percent,stage); end
    end

    function response = conduction(sigma,fields,startPercent,name)
        report(startPercent,name+" model: assembling system");
        nz = numel(dz);
        half = dz./(2*sigma);
        perArea = 1./(half(1:end-1)+half(2:end));
        D = diff(speye(nz));
        A = kron(spdiags((sigma.*dz)',0,nz,nz),plane)+ ...
            kron(D'*spdiags(h^2*perArea',0,nz-1,nz-1)*D,speye(nx*ny));
        g = coverage(surface)*h^2/half(1);
        N = size(A,1);
        A = A+sparse(surface,surface,g,N,N);
        rhs = sparse(surface,1,g.*positive,N,1);
        % Iterative solve bounds fill-in on the finer grid.
        d = 1./sqrt(diag(A));
        S = spdiags(d,0,N,N);
        balanced = S*A*S;
        report(startPercent+8,name+" model: factoring preconditioner");
        factor = ichol(balanced,struct('type','ict','droptol',1e-3));
        report(startPercent+18,name+" model: solving potentials");
        [v,flag] = pcg(balanced,full(d.*rhs),1e-10,1500,factor,factor');
        u = d.*v;
        if flag~=0
            error("iontophoresis:Convergence","Conduction solve did not converge.");
        end
        report(startPercent+28,name+" model: computing currents");
        flux = g.*(double(positive)-u(surface));
        netIn = sum(flux(positive));
        % Terminal imbalance also detects cancellation in very resistive designs.
        if ~isfinite(netIn) || netIn<=0 || abs(sum(flux))>1e-6*netIn
            error("iontophoresis:Convergence","Terminal currents failed the conservation check.");
        end
        requiredVoltage = totalMA*1e-3/netIn;
        scale = min(requiredVoltage,maxVoltage);
        flux = flux*scale;
        response = struct("voltage",scale,"requiredVoltage",requiredVoltage, ...
            "limited",requiredVoltage>maxVoltage,"resistanceOhm",1/netIn, ...
            "padMA",accumarray(contactId(surface),flux)*1e3);
        if ~fields
            return
        end
        potential = reshape(u*scale,ny,nx,nz);
        normal = zeros(ny,nx);
        normal(surface) = flux/h^2;
        [ex,ey,~] = gradient(-potential,h,h,1);
        interior = -diff(potential,1,3).*reshape(perArea,1,1,[]);
        faceJ = cat(3,normal,interior,zeros(ny,nx));
        ez = (faceJ(:,:,1:end-1)+faceJ(:,:,2:end))./reshape(2*sigma,1,1,[]);
        response.potential = potential;
        response.field = hypot(hypot(ex,ey),ez);
        response.normal = normal;
    end
end

function L = chain(n)
% Cell-to-cell differences omit exterior faces (electrical insulation).
D = sparse(1:n-1,1:n-1,-1,n-1,n)+sparse(1:n-1,2:n,1,n-1,n);
L = D'*D;
end
