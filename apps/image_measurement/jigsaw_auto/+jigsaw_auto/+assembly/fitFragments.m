function [spin,shift,groups,edges,residual] = fitFragments(links,required,blocked,inside,masks,centers,optimize,polish,images)
if nargin<8, polish=false; end
if nargin<7, optimize=true; end
% Each row maps the right fragment to the left with a complex similarity.
% Fit a forest, then allow extra contacts only when their poses close a loop.
n = numel(inside);
radius = sqrt(cellfun(@numel,inside))/2;
% Exact quarter-turn matches on a shared pixel lattice have no sampling
% drift. Do not average neighboring translations into a fractional pose.
lattice = ~isempty(links) && all(all(links(:,4:7)==round(links(:,4:7)))) && ...
    all(sum(links(:,4:5).^2,2)==1);
% A filled rectangle on the lattice stays axis aligned. Its intersection
% area counts exactly the same pixels as a mask lookup. Edited exclusions
% still require the expanded forbidden footprint.
extent = [];
if lattice && isempty(blocked) && all(cellfun(@numel,inside)==reshape(cellfun(@numel,masks),1,[]))
    extent = zeros(1,n);
    for k=1:n
        extent(k) = complex(size(masks{k},2),size(masks{k},1));
    end
end
forced = ismember(links(:,1:2),required,'rows');
allowed = ~ismember(links(:,1:2),blocked,'rows');
order = [find(forced);find(allowed & ~forced)];
% For dense continuous searches, seed growth with independently closed
% triangles. Never alter the measured costs or vote through an excluded cut.
% Four relative edge choices already describe every half-turn of two
% strips. Only the denser sliding-window search has competing landmarks.
% If every tree edge can already be withheld in turn, keep that search.
treeBudget = 8;
minimumGlobalPieces = 16;
regional = polish && ~lattice && n>treeBudget && n<minimumGlobalPieces && ...
    isempty(required) && isempty(blocked);
if regional && size(links,1)>n*(n-1)/2
    % Tiny differences in contour interpolation must not decide ties
    % between mutually exclusive poses. Keep nine decimal places before
    % comparing drift, far below the pixel tolerance.
    links = round(links*1e9)/1e9;
end
cycleOrder = [];
if n>treeBudget && ~lattice && size(links,1)>2*n*(n-1)
    free = find(allowed & ~forced);
    support = jigsaw_auto.assembly.triangleSupport(links(free,:),centers,radius);
    if any(support)
        % A corroborating pair with two unit costs and half a tolerance
        % of drift counts as one additional vote in the seed ranking.
        [~,rank] = sort((1+links(free,3))./(1+4*support));
        cycleOrder = [find(forced);free(rank)];
    end
end
best = -inf;
% Rebuild from alternate cuts by withholding one of the initial tree edges.
% Limit the number of whole-board trials on large fragment collections.
omit = 0;
for attempt=1:min(n,treeBudget)+double(~isempty(cycleOrder))
    proposal = order;
    skip = 0;
    if attempt>treeBudget
        proposal = cycleOrder;
    elseif attempt>numel(omit)
        continue
    elseif attempt>1
        % Nearby windows can encode the very same pose. Withhold the
        % whole contact unless the user explicitly locked this pair.
        edge = omit(attempt);
        skip = edge;
        if ~forced(edge)
            samePair = all(links(order,1:2)==links(edge,1:2),2);
            proposal = order(~samePair);
        end
    end
    [a,t,g,tree] = grow(links,proposal,skip,inside,masks,blocked,extent);
    if attempt==1
        if lattice
            % Reconsider the least reliable cuts first. The sorted input
            % visits the most reliable edges first when growing the tree.
            tree = flipud(tree);
        end
        omit = [0;tree];
    end
    % Do not discard an entire loop because one locally attractive fit
    % accumulated drift. Recheck all contacts after the joint adjustment.
    [ids,errors] = consistent(links,a,t,g,centers,radius,allowed,double(~lattice));
    if ~all(ismember(required,links(ids,1:2),'rows'))
        continue
    end
    % Two paths can each drift by one tolerance. Use these near closures
    % only to propose a joint fit. Every accepted edge must still pass.
    nearby = [];
    if ~lattice
        nearby = consistent(links,a,t,g,centers,radius,allowed,2);
    end
    if numel(nearby)>n-numel(unique(g))
        [trial,move] = refine(links(nearby,:),a,t,g,centers,radius);
        [more,drift] = consistent(links,trial,move,g,centers,radius,allowed,1);
        if all(ismember(ids,more)) && (numel(more)>numel(ids) || sum(drift.^2)<sum(errors.^2)) && ...
                validGroups(trial,move,g,inside,masks,blocked)
            a = trial;
            t = move;
            ids = more;
            errors = drift;
        end
    end
    % Distinct, inexpensive closures corroborate a placement. Duplicate
    % windows along one cut get only one vote.
    quality = sum(1./(1+links(ids,3)+errors));
    if numel(ids)>=n && all(g==g(1))
        % A nearly full common frame corroborates at most one additional
        % contact. Open and nonrectangular outlines receive no penalty.
        quality = quality+frameVote(a,t,inside,masks,radius);
    end
    % A triangle proposal must close at least one real loop and
    % preserve connectivity after the usual overlap and drift checks.
    if attempt>treeBudget && (numel(ids)<=numel(tree) || ...
            (isfinite(best) && numel(unique(g))>numel(unique(groups))))
        continue
    end
    if quality>best
        best = quality;
        spin = a;
        shift = t;
        groups = g;
        edges = links(ids,:);
        residual = errors;
    end
end
if ~isfinite(best)
    error("jigsaw_auto:NoFit","The requested cuts cannot meet without overlap. Undo a lock or select another pair.");
end
% Try moving connected subassemblies across weak bridges. Preserve every
% internal contact and every locked pair while comparing alternative joins.
if optimize && n>=minimumGlobalPieces && ~lattice && nnz(allowed)>2*n*(n-1)
    [spin,shift,~,~] = repairCuts(links,spin,shift,groups,inside,masks,centers,radius,allowed,required,blocked,regional);
    [spin,shift,ids,errors] = jointRepair(links,spin,shift,groups,inside,masks,centers,radius,allowed,required,blocked);
    edges=links(ids,:);residual=errors;
    quality=sum(1./(1+edges(:,3)+residual));
    for factor=[1.25 1.5 1.75]
        [trial,move,group]=syncPoses(links(allowed,:),centers,radius,factor);
        if numel(unique(group))>numel(unique(groups)) || any(~isfinite(trial)) || ...
                any(~isfinite(move)) || any(abs(trial)<eps)
            continue
        end
        [trial,move,valid]=settleOverlaps(trial,move,group,inside,masks,centers,blocked);
        if ~valid,continue,end
        [trial,move,more,drift]=jointRepair(links,trial,move,group,inside,masks,centers,radius,allowed,required,blocked);
        value=sum(1./(1+links(more,3)+drift));
        if numel(more)<size(edges,1) || value<=quality || ~all(ismember(required,links(more,1:2),'rows')),continue,end
        if ~sameComponents(links(more,1:2),group),continue,end
        spin=trial;shift=move;groups=group;edges=links(more,:);quality=value;
    end
    [spin,shift,~,~] = relocate(links,spin,shift,groups,inside,masks,centers,radius,allowed,required,blocked);
    [spin,shift,ids,errors] = jointRepair(links,spin,shift,groups,inside,masks,centers,radius,allowed,required,blocked);
    edges=links(ids,:);residual=errors;
end

% Only a common camera plane justifies suppressing independent scale drift.
if polish && ~lattice && all(groups==groups(1))
    [spin,shift,edges,residual] = refinePhoto(spin,shift,edges,residual, ...
        groups,links,inside,masks,centers,radius,blocked);
    if isempty(required) && isempty(blocked) && frameVote(spin,shift,inside,masks,radius)==0
        [a,t,regular] = jigsaw_auto.assembly.curvedFrame(images,masks,centers,radius,links);
        best = sum(1./(1+edges(:,3)+residual));
        shifts = [t;regular];
        for proposal=1:size(shifts,1)
            [trial,move,valid] = settleOverlaps(a,shifts(proposal,:),groups,inside,masks,centers,blocked);
            if ~valid,continue,end
            [ids,errors] = consistent(links,trial,move,groups,centers,radius,allowed,1);
            value = sum(1./(1+links(ids,3)+errors));
            % A full row and column should predict the same position.
            % Count agreement at each end only once per piece.
            if proposal==2
                delta = move-regular;
                value = value+sum(abs(delta-mean(delta))<=1)/n;
            end
            % Require two independent measured cycles across a connected
            % graph, including contacts beyond the grid's own neighbors.
            if numel(ids)>n && sameComponents(links(ids,1:2),groups) && ...
                    frameVote(trial,move,inside,masks,radius)>0 && value>best
                spin = trial;
                shift = move;
                edges = links(ids,:);
                residual = errors;
                % Prefer measured contours once they close. A spacing
                % prior may rescue an open layout, never stretch a fit.
                break
            end
        end
        % A proposed grid can itself fail. Reopen weak cuts in the
        % remaining graph, moving each branch as a rigid unit before
        % fitting nearby contacts together. Never loosen an edited join.
        if n>treeBudget && (isempty(a) || (regional && frameVote(spin,shift,inside,masks,radius)==0))
            [trial,move,~,~] = repairCuts(links,spin,shift,groups,inside,masks,centers,radius,allowed,required,blocked,regional);
            [trial,move,ids,errors] = jointRepair(links,trial,move,groups,inside,masks,centers,radius,allowed,required,blocked);
            if numel(ids)>size(edges,1) && sum(1./(1+links(ids,3)+errors))>best && ...
                    sameComponents(links(ids,1:2),groups)
                spin = trial;
                shift = move;
                edges = links(ids,:);
                residual = errors;
            end
        end
    end
    if regional && size(edges,1)>n && frameVote(spin,shift,inside,masks,radius)>0
        [~,labels] = jigsaw_auto.assembly.paintFragments(images,masks,inside,spin,shift,groups);
        [y,x] = find(jigsaw_auto.pixels.perimeter(labels>0));
        [~,axis] = jigsaw_auto.assembly.frameSupport(complex(x,y),nnz(labels));
        [image,labels,offset] = jigsaw_auto.assembly.paintFragments(images,masks,inside,spin*axis,shift*axis,groups);
        change = jigsaw_auto.assembly.bandOffsets(image,labels,spin.*centers*axis+offset,median(2*radius));
        if ~isempty(change)
            move = shift+change/axis;
            near = consistent(links,spin,move,groups,centers,radius,allowed,1);
            [trial,move] = jigsaw_auto.assembly.alignSeams( ...
                masks,links(near,1:2),spin,move,centers,radius,true);
            [trial,move,valid] = settleOverlaps(trial,move,groups,inside,masks,centers,blocked);
            [ids,errors] = consistent(links,trial,move,groups,centers,radius,allowed,1);
            if valid && numel(ids)>n && sameComponents(links(ids,1:2),groups) && ...
                    frameVote(trial,move,inside,masks,radius)>0
                spin = trial;
                shift = move;
                edges = links(ids,:);
                residual = errors;
            end
        end
    end
end
end

function vote = frameVote(a,t,inside,masks,radius)
rim = cell(size(inside));
for k=1:numel(inside)
    points = inside{k};
    border = jigsaw_auto.pixels.perimeter(masks{k});
    rim{k} = a(k)*points(border(masks{k}))+t(k);
end
area = sum(4*radius(:).^2.*abs(a(:)).^2);
vote = jigsaw_auto.assembly.frameSupport(vertcat(rim{:}),area);
end

function [a,t,edges,residual] = refinePhoto(a,t,edges,residual,g,links,inside,masks,centers,radius,blocked)
n = numel(a);
compact = frameVote(a,t,inside,masks,radius)>0;
if compact
    % Half a pixel is the rounding uncertainty across a typical face.
    spread = (max(abs(a))-min(abs(a)))*2*median(radius);
    if size(edges,1)<n
        return
    end
    % Beyond the allowed 1.5 scale ratio, size differences cannot come
    % from scale alone. These unequal pieces lack a shared pitch to
    % constrain sliding, so fit exterior lines after the internal seams.
    unequal = max(radius)>1.5*min(radius);
    proposed = edges;
    [trial,move] = jigsaw_auto.assembly.alignSeams( ...
        masks,edges(:,1:2),a,t,centers,radius,spread<.5 || unequal);
    if spread<.5
        % Stay inside the measured join tolerance. A full frame update
        % can otherwise be discarded because of one tight contact.
        drift = discrepancy(edges,trial,move,centers,radius);
        tight = drift>1;
        if any(tight)
            fraction = min((1-residual(tight))./(drift(tight)-residual(tight)));
            move = t+fraction*(move-t);
            trial = a+fraction*(trial-a);
        end
    end
    [trial,move,valid] = settleOverlaps(trial,move,g,inside,masks,centers,blocked);
    if ~valid,return,end
else
    % A bridge has no other path to check its rotation. Turn the entire
    % branch about that same pair, retaining every internal measurement.
    best = 0;
    pairs = edges(:,1:2);
    for k=1:size(pairs,1)
        i = pairs(k,1);
        j = pairs(k,2);
        right = branch(pairs,1:size(pairs,1),k,j,n);
        if right(i),continue,end
        choices = links(all(links(:,1:2)==[i j],2),:);
        % Bound the search to the four best measured poses per pair.
        for q=1:min(4,size(choices,1))
            spin = a(i)*complex(choices(q,4),choices(q,5))/a(j);
            if abs(angle(spin))<=pi/4,continue,end
            offset = t(i)+a(i)*complex(choices(q,6),choices(q,7))-spin*t(j);
            u = a;
            z = t;
            u(right) = spin*a(right);
            z(right) = spin*t(right)+offset;
            if frameVote(u,z,inside,masks,radius)==0,continue,end
            [u,z,clearance] = settleOverlaps(u,z,g,inside,masks,centers,blocked);
            if ~clearance,continue,end
            score = frameVote(u,z,inside,masks,radius)/(1+choices(q,3));
            if score>best
                trial = u;
                move = z;
                proposed = edges;
                proposed(k,:) = choices(q,:);
                best = score;
            end
        end
    end
    if best==0,return,end
end
drift = discrepancy(proposed,trial,move,centers,radius);
if all(drift<=1) && frameVote(trial,move,inside,masks,radius)>0
    a = trial;
    t = move;
    edges = proposed;
    residual = drift;
end
end

function connected = branch(pairs,tree,edge,start,n)
connected = false(1,n);
connected(start) = true;
tree = tree(tree~=edge);
for step=1:n
    previous = connected;
    for k=reshape(tree,1,[])
        i = pairs(k,1);
        j = pairs(k,2);
        if connected(i) || connected(j),connected([i j])=true;end
    end
    if isequal(previous,connected),break,end
end
end

function yes = sameComponents(pairs,groups)
% Accepted contacts must still span every existing component.
connected=1:numel(groups);
for k=1:size(pairs,1)
    i=pairs(k,1);j=pairs(k,2);
    connected(connected==connected(j))=connected(i);
end
yes=numel(unique(connected))==numel(unique(groups));
end

function [a,t,valid] = settleOverlaps(a,t,g,inside,masks,centers,blocked)
% A relaxed tree is only an intermediate hypothesis. Move nearby faces
% apart by the smallest displacement and reapply the original overlap
% and scale constraints before it can compete with the measured layout.
n=numel(g);valid=false;
for pass=1:12
    changed=false;
    for i=1:n
        for j=find(g==g(i) & (1:n)>i)
            overlap=pairOverlap(i,j,a,t,inside,masks);
            if overlap<=.025,continue,end
            if overlap>.12,return,end
            scale=min(abs(a([i j])));
            direction=a(j)*centers(j)+t(j)-a(i)*centers(i)-t(i);
            direction=direction/max(eps,abs(direction));
            % Steps increase in length. Within a step prefer the least
            % deflection, independent of roundoff in the complex norm.
            separation=0;
            for step=.25:.25:6
                for angle=[0 -30 30 -60 60 -90 90 -120 120 -150 150 180]
                    offset=step*scale*direction*exp(1i*angle*pi/180);
                    move=t;move(i)=move(i)-offset/2;move(j)=move(j)+offset/2;
                    value=pairOverlap(i,j,a,move,inside,masks);
                    if value<=.025
                        separation=offset;
                        break
                    end
                end
                if separation~=0,break,end
            end
            if separation==0,return,end
            t(i)=t(i)-separation/2;t(j)=t(j)+separation/2;changed=true;
        end
    end
    if ~changed,break,end
end
valid=validGroups(a,t,g,inside,masks,blocked);
end

function value=pairOverlap(i,j,a,t,inside,masks)
mask=masks{i};
h=size(masks{j},1);w=size(masks{j},2);
corners=(complex([1 w w 1],[1 1 h h])*a(j)+t(j)-t(i))/a(i);
if max(real(corners))<0 || min(real(corners))>size(mask,2)+1 || ...
        max(imag(corners))<0 || min(imag(corners))>size(mask,1)+1
    value=0;return
end
z=(inside{j}*a(j)+t(j)-t(i))/a(i);
x=round(real(z));y=round(imag(z));take=x>=1 & x<=size(mask,2) & y>=1 & y<=size(mask,1);
value=nnz(mask(y(take)+(x(take)-1)*size(mask,1)))/min(numel(inside{i}),numel(inside{j}));
end

function [a,t,g]=syncPoses(links,centers,radius,factor)
n=numel(centers);
[~,ix]=sort(links(:,3));[~,first]=unique(links(ix,1:2),'rows','stable');
pairs=ix(first);
% Top distinct pair measurements plus the cheapest links needed to span.
keep=false(size(pairs));keep(1:min(numel(pairs),ceil(factor*n)))=true;
g=1:n;
for k=1:numel(pairs)
 i=links(pairs(k),1);j=links(pairs(k),2);
 if g(i)~=g(j),keep(k)=true;g(g==g(j))=g(i);end
end
selected=pairs(keep);
edges=links(selected,:);i=edges(:,1);j=edges(:,2);m=numel(i);
u=complex(edges(:,4),edges(:,5));v=complex(edges(:,6),edges(:,7));centers=centers(:);
z=u.*centers(j)+v-centers(i);
D=zeros(m,n);
R=zeros(m,n);
for k=1:m
 D(k,[i(k),j(k)])=[-1 1];
 R(k,[i(k),j(k)])=[-u(k)/abs(u(k)) 1];
end
[~,anchors]=unique(g);
free=true(1,n);free(anchors)=false;
raw=1./(1+edges(:,3)).^2;
weight=raw;
for iteration=1:10
 w=sqrt(weight);
 rotationMatrix=R(:,free).*w;
 rotationTarget=-sum(R(:,~free),2).*w;
 % Solve the complex system in real coordinates on every runtime.
 solution=[real(rotationMatrix) -imag(rotationMatrix); ...
     imag(rotationMatrix) real(rotationMatrix)]\[real(rotationTarget);imag(rotationTarget)];
 count=nnz(free);
 angle=ones(n,1);
 angle(free)=complex(solution(1:count),solution(count+1:end));
 angle=angle./max(eps,abs(angle));
 scale=zeros(n,1);
 scale(free)=(D(:,free).*w)\(log(abs(u)).*w);
 a=angle.*exp(scale);
 p=zeros(n,1);
 positionTarget=a(i).*z.*w;
 position=(D(:,free).*w)\[real(positionTarget) imag(positionTarget)];
 p(free)=complex(position(:,1),position(:,2));
 t=p-a.*centers;
 rotation=abs(a(i).*u-a(j));
 error=(abs(a(i).*z-p(j)+p(i))+rotation.*radius(j).')./max(4,.125*radius(j).');
 % Cauchy weighting retains plausible loops but downweights incompatible
 % directions or translations relative to the observed piece size.
 weight=raw./(1+(error/2).^2);
end
a=a.';t=t.';
end

function [a,t,ids,errors] = jointRepair(links,a,t,g,inside,masks,centers,radius,allowed,required,blocked)
% Refit a whole component with nearby independent measurements. A candidate
% may replace a weak tree edge, but must preserve connected components,
% explicit locks, and nonoverlapping interiors.
[ids,errors]=consistent(links,a,t,g,centers,radius,allowed,1);
n=numel(g);
best=sum(1./(1+links(ids,3)+errors));
for pass=1:3
    changed=false;
    for limit=[1.5 2 3]
        [near,drift]=consistent(links,a,t,g,centers,radius,allowed,limit);
        if numel(near)<=n-numel(unique(g)) || ~sameComponents(links(near,1:2),g)
            continue
        end
        measured=links(near,:);
        % Robustly downweight contacts bordering the proposed neighborhood.
        measured(:,3)=(1+measured(:,3)).*sqrt(1+(drift/1.5).^2)-1;
        [trial,move]=refine(measured,a,t,g,centers,radius);
        if any(~isfinite(trial)) || any(~isfinite(move)),continue,end
        for step=[1 .75 .5 .25]
            candidate=a+step*(trial-a);
            shift=t+step*(move-t);
            [more,err]=consistent(links,candidate,shift,g,centers,radius,allowed,1);
            quality=sum(1./(1+links(more,3)+err));
            if quality<=best+1e-6 || ~all(ismember(required,links(more,1:2),'rows'))
                continue
            end
            % Keep connectivity inside each original component.
            if ~sameComponents(links(more,1:2),g),continue,end
            if ~validGroups(candidate,shift,g,inside,masks,blocked)
                [candidate,shift,valid]=settleOverlaps(candidate,shift,g,inside,masks,centers,blocked);
                if ~valid,continue,end
                [more,err]=consistent(links,candidate,shift,g,centers,radius,allowed,1);
                quality=sum(1./(1+links(more,3)+err));
                if quality<=best+1e-6 || ~all(ismember(required,links(more,1:2),'rows')),continue,end
                if ~sameComponents(links(more,1:2),g),continue,end
            end
            a=candidate;t=shift;ids=more;errors=err;best=quality;changed=true;
            break
        end
    end
    if ~changed,break,end
end
end

function [a,t,ids,errors] = repairCuts(links,a,t,g,inside,masks,centers,radius,allowed,required,blocked,joint)
% Split the accepted graph at a small cut, and compare coherent relative
% poses between the two internally unchanged components. Rank candidates
% by both raw edge evidence and repeated transform bins.
[ids,errors] = consistent(links,a,t,g,centers,radius,allowed,1);
n=numel(g);
for pass=1:2
    best=0;bestA=a;bestT=t;
    % Store one transform per cut, including moves blocked by another
    % branch in its current pose. Test occupancy after both have moved.
    pairs=links(ids,1:2);
    % A maximum-evidence spanning forest exposes small cuts through weak
    % loops as well as bridges. Inspect a bounded number of disputed joins.
    strength=1./(1+links(ids,3)+errors);
    if numel(strength)<2,break,end
    [~,rank]=sort(strength,'descend');
    component=1:n;tree=zeros(size(pairs,1),1);used=0;
    for k=reshape(rank,1,[])
        i=pairs(k,1);j=pairs(k,2);
        if component(i)~=component(j)
            component(component==component(j))=component(i);
            used=used+1;tree(used)=k;
        end
    end
    tree=tree(1:used);
    capacity = numel(ids)*double(joint);
    moving = false(capacity,n);
    rotations = zeros(capacity,n);
    shifts = zeros(capacity,n);
    for edge=reshape(tree,1,[])
        i=pairs(edge,1);j=pairs(edge,2);
        left=branch(pairs,tree,edge,i,n);
        if left(j),continue,end
        right=(g==g(i)) & ~left;
        if nnz(left)<nnz(right),tmp=left;left=right;right=tmp;end
        crossing=allowed & (reshape(left(links(:,1)) & right(links(:,2)),[],1)| ...
            reshape(right(links(:,1)) & left(links(:,2)),[],1));
        candidates=find(crossing);
        if numel(candidates)<2,continue,end
        oldEdges=reshape(left(pairs(:,1)) & right(pairs(:,2)) | right(pairs(:,1)) & left(pairs(:,2)),[],1);
        oldCount=nnz(oldEdges);
        % A small cut is worth reconsidering, but a user's lock must not
        % be broken when moving either side of it.
        if oldCount>3 || any(ismember(pairs(oldEdges,:),required,'rows'))
            continue
        end
        old=sum(strength(oldEdges));
        [proposalSpin,proposalShift,order] = bridgeProposals(links(candidates,:),a,t,right,centers,radius);
        gain = 0;
        for k=reshape(order,1,[])
            trial=a;trial(right)=proposalSpin(k)*a(right);
            move=t;move(right)=proposalSpin(k)*t(right)+proposalShift(k);
            drift=discrepancy(links(candidates,:),trial,move,centers,radius);
            keep = exclusive(links(candidates,:),drift,1);
            if numel(keep)<2,continue,end
            quality=sum(1./(1+links(candidates(keep),3)+drift(keep)));
            % A single rival contact does not justify tearing a group apart.
            if numel(keep)<oldCount,continue,end
            if joint && quality-old>gain
                gain = quality-old;
                moving(edge,:) = right;
                rotations(edge,:) = trial;
                shifts(edge,:) = move;
            end
            if quality-old<=best,continue,end
            if conflict(find(left),find(right),trial,move,inside,masks,blocked),continue,end
            best=quality-old;bestA=trial;bestT=move;
        end
    end
    % Keep a feasible single move. Joint displacement is needed only
    % when the branches obstruct one another.
    active = find(any(moving,2) & best==0).';
    for i=active
        for j=active(active>i)
            if any(moving(i,:) & moving(j,:)),continue,end
            trial=rotations(i,:);
            move=shifts(i,:);
            part=moving(j,:);
            trial(part)=rotations(j,part);
            move(part)=shifts(j,part);
            [next,drift]=consistent(links,trial,move,g,centers,radius,allowed,1);
            gain=sum(1./(1+links(next,3)+drift))-sum(strength);
            if gain<=best || numel(next)<=numel(ids) || ~sameComponents(links(next,1:2),g)
                continue
            end
            if validGroups(trial,move,g,inside,masks,blocked)
                best=gain;bestA=trial;bestT=move;
            end
        end
    end
    if best<=0,break,end
    a=bestA;t=bestT;
    [ids,errors]=consistent(links,a,t,g,centers,radius,allowed,1);
end
end

function [spin,move,order] = bridgeProposals(edges,a,t,right,centers,radius)
i=edges(:,1);j=edges(:,2);a=a(:);t=t(:);
spin=a(i).*complex(edges(:,4),edges(:,5))./a(j);
move=t(i)+a(i).*complex(edges(:,6),edges(:,7))-spin.*t(j);
reverse=reshape(right(i),[],1);
move(reverse)=-move(reverse)./spin(reverse);
spin(reverse)=1./spin(reverse);
z=a.*centers(:)+t;
center=mean(z(right));
point=spin*center+move;
scale=median(abs(a(right)));
width=max(4,median(radius(right))*.125)*scale;
span=max(width,max(abs(z(right)-center)));
angleWidth=min(.25,width/span);
features=[real(point)/width imag(point)/width angle(spin)/angleWidth log(abs(spin))/angleWidth];
order = rankProposals(features,edges);
end

function [a,t,ids,errors] = relocate(links,a,t,g,inside,masks,centers,radius,allowed,required,blocked)
% Reconsider each piece against all other fixed neighbors. Require two
% independently measured contacts and preserve the exact overlap contract.
[ids,errors] = consistent(links,a,t,g,centers,radius,allowed,1);
n=numel(g);
for pass=1:3
    changed=false;
    for k=1:n
        group=find(g==g(k));
        other=group(group~=k);
        if numel(other)<2,continue,end
        crossing=allowed & ((links(:,1)==k & ismember(links(:,2),other)) | ...
            (links(:,2)==k & ismember(links(:,1),other)));
        candidates=find(crossing);
        if numel(candidates)<2,continue,end
        incident=links(ids,1)==k | links(ids,2)==k;
        old=sum(1./(1+links(ids(incident),3)+errors(incident)));
        oldCount=nnz(incident);
        [spins,moves,order] = pieceProposals(links(candidates,:),a,t,k,centers,radius);
        best=old;bestSpin=a(k);bestMove=t(k);
        known=required(any(required==k,2),:);
        for j=reshape(order,1,[])
            trial=a;trial(k)=spins(j);
            move=t;move(k)=moves(j);
            drift=discrepancy(links(candidates,:),trial,move,centers,radius);
            keep = exclusive(links(candidates,:),drift,1);
            if numel(keep)<2,continue,end
            quality=sum(1./(1+links(candidates(keep),3)+drift(keep)));
            if numel(keep)<2 || numel(keep)<=oldCount || quality<best+.03 || ...
                    ~all(ismember(known,links(candidates(keep),1:2),'rows'))
                continue
            end
            if conflict(other,k,trial,move,inside,masks,blocked),continue,end
            [allIds,~]=consistent(links,trial,move,g,centers,radius,allowed,1);
            if ~sameComponents(links(allIds,1:2),g),continue,end
            best=quality;bestSpin=trial(k);bestMove=move(k);
        end
        if best>old
            a(k)=bestSpin;t(k)=bestMove;changed=true;
            [ids,errors]=consistent(links,a,t,g,centers,radius,allowed,1);
        end
    end
    if ~changed,break,end
end
end

function [spin,move,order] = pieceProposals(edges,a,t,k,centers,radius)
i=edges(:,1);j=edges(:,2);a=a(:);t=t(:);
unit=complex(edges(:,4),edges(:,5));delta=complex(edges(:,6),edges(:,7));
spin=a(i).*unit;move=t(i)+a(i).*delta;
reverse=i==k;
spin(reverse)=a(j(reverse))./unit(reverse);
move(reverse)=t(j(reverse))-spin(reverse).*delta(reverse);
center=spin*centers(k)+move;
width=max(4,.125*radius(k))*median(abs(spin));
angleWidth=min(.25,width/max(width,radius(k)*median(abs(spin))));
features=[real(center)/width imag(center)/width angle(spin)/angleWidth log(abs(spin))/angleWidth];
order = rankProposals(features,edges);
end

function order = rankProposals(features,edges)
% Repeated relative-pose bins receive at most one vote from each pair.
% Offset the bins once to avoid losing corroboration at a grid boundary.
raw=1./(1+edges(:,3));
priority=zeros(size(raw));
for phase=[0 .5]
    bins=floor(features+phase);
    [~,~,bin]=unique(bins,'rows');
    [~,~,pair]=unique([bin edges(:,1:2)],'rows');
    best=accumarray(pair,raw,[max(pair) 1],@max);
    [~,first]=unique(pair,'stable');
    votes=accumarray(bin(first),best(pair(first)),[max(bin) 1]);
    priority=max(priority,votes(bin));
end
[~,rank]=sort(priority,'descend');
[~,cheap]=sort(edges(:,3));
order=unique([rank(1:min(24,end));cheap(1:min(16,end))],'stable');
end

function [a,t,g,tree] = grow(links,order,omit,inside,masks,blocked,extent)
n = numel(inside);
g = 1:n;
a = ones(1,n);
t = zeros(1,n);
tree = zeros(n-1,1);
count = 0;
for index=1:numel(order)
    k = order(index);
    i = links(k,1);
    j = links(k,2);
    if k==omit || g(i)==g(j)
        continue
    end
    left = find(g==g(i));
    right = find(g==g(j));
    spin = a(i)*complex(links(k,4),links(k,5))/a(j);
    offset = t(i)+a(i)*complex(links(k,6),links(k,7))-spin*t(j);
    trial = a;
    trial(right) = spin*a(right);
    move = t;
    move(right) = spin*t(right)+offset;
    if isempty(extent)
        overlaps = conflict(left,right,trial,move,inside,masks,blocked);
    else
        overlaps = rectangleConflict(left,right,trial,move,extent);
    end
    if overlaps
        continue
    end
    a = trial;
    t = move;
    g(right) = g(i);
    count = count+1;
    tree(count) = k;
    if count==n-1
        break
    end
end
tree = tree(1:count);
end

function bad = rectangleConflict(left,right,a,t,extent)
% Transform opposite pixel centers and count the inclusive intersection.
first = (1+1i)*a+t;
last = extent.*a+t;
width = sharedPixels(real(first),real(last),left,right);
height = sharedPixels(imag(first),imag(last),left,right);
area = real(extent).*imag(extent);
bad = any(any(interiorOverlap(width.*height,min(area(left).',area(right)))));
end

function bad = interiorOverlap(hits,smallerArea)
% Permit a thin raster rim, up to 2.5 percent of the smaller face.
bad = hits>.025*smallerArea;
end

function count = sharedPixels(first,last,left,right)
lo = min(first,last);
hi = max(first,last);
count = max(0,1+min(hi(left).',hi(right))-max(lo(left).',lo(right)));
end

function valid = validGroups(a,t,g,inside,masks,blocked)
valid = true;
for i=1:numel(g)
    others = find(g==g(i) & (1:numel(g))>i);
    if ~isempty(others) && conflict(i,others,a,t,inside,masks,blocked)
        valid = false;
        return
    end
end
end

function bad = conflict(left,right,a,t,inside,masks,blocked)
% Reject accumulated scale drift, shared interiors or a forbidden contact
% reintroduced indirectly by a third piece.
scale = abs(a([left right]));
bad = true;
if max(scale)>1.5*min(scale)
    return
end
for i=left
    for j=right
        mask = masks{i};
        forbidden = ~isempty(blocked) && ismember(sort([i j]),blocked,'rows');
        % A transformed bounding rectangle encloses every source pixel.
        % Reject disjoint rectangles before projecting an entire face.
        % Keep a full pixel of slack for rounding and the forbidden rim.
        h = size(masks{j},1);
        w = size(masks{j},2);
        corners = complex([1 w w 1],[1 1 h h]);
        bounds = (corners*a(j)+t(j)-t(i))/a(i);
        padding = 1+3*double(forbidden);
        if max(real(bounds))<1-padding || min(real(bounds))>size(mask,2)+padding || ...
                max(imag(bounds))<1-padding || min(imag(bounds))>size(mask,1)+padding
            continue
        end
        z = (inside{j}*a(j)+t(j)-t(i))/a(i);
        if forbidden
            mask = jigsaw_auto.pixels.expand(jigsaw_auto.pixels.surround(mask,[3 3]),ones(7));
            z = z+3+3i;
        end
        x = round(real(z));
        y = round(imag(z));
        take = x>=1 & x<=size(mask,2) & y>=1 & y<=size(mask,1);
        hits = nnz(mask(y(take)+(x(take)-1)*size(mask,1)));
        if interiorOverlap(hits,min(numel(inside{i}),numel(inside{j})))
            return
        end
    end
end
bad = false;
end

function [ids,errors] = consistent(links,a,t,g,centers,radius,allowed,limit)
ids = find(allowed & reshape(g(links(:,1))==g(links(:,2)),[],1));
if isempty(ids)
    errors = zeros(0,1);
    return
end
errors = discrepancy(links(ids,:),a,t,centers,radius);
keep = exclusive(links(ids,:),errors,limit);
ids = ids(keep);
errors = errors(keep);
end

function keep = exclusive(edges,errors,limit)
% Competing relative rotations of a pair can contribute only one vote.
keep = find(errors<=limit);
if numel(keep)<2
    return
end
[~,rank] = sort(edges(keep,3)+errors(keep));
keep = keep(rank);
[~,first] = unique(edges(keep,1:2),'rows','stable');
keep = keep(first);
end

function error = discrepancy(edges,a,t,centers,radius)
% Compare the center and a second point one typical radius away.
i = edges(:,1);
j = edges(:,2);
a = a(:);
t = t(:);
centers = centers(:);
radius = radius(:);
delta = a(i).*complex(edges(:,4),edges(:,5))-a(j);
offset = t(i)+a(i).*complex(edges(:,6),edges(:,7))-t(j);
% Allow four raster pixels or one eighth of a radius on larger scans.
error = (abs(delta.*centers(j)+offset)+abs(delta).*radius(j))./ ...
    (abs(a(j)).*max(4,.125*radius(j)));
end

function [a,t] = refine(edges,a,t,g,centers,radius)
% Weighted least squares on two landmarks per measured contact. One
% fixed fragment removes the arbitrary similarity of each component.
n = numel(g);
count = size(edges,1);
design = zeros(2*count,2*n);
for k=1:count
    i = edges(k,1);
    j = edges(k,2);
    z = centers(j)+[-1;1]*radius(j);
    mapped = complex(edges(k,4),edges(k,5))*z+complex(edges(k,6),edges(k,7));
    design(2*k-1:2*k,[i j i+n j+n]) = [mapped -z ones(2,1) -ones(2,1)]/(1+edges(k,3));
end
[~,anchors] = unique(g);
free = true(1,2*n);
free([anchors anchors+n]) = false;
values = [a t].';
rhs = -design(:,~free)*values(~free);
matrix = design(:,free);
system = [real(matrix) -imag(matrix);imag(matrix) real(matrix)];
solution = system\[real(rhs);imag(rhs)];
half = numel(solution)/2;
values(free) = complex(solution(1:half),solution(half+1:end));
a = reshape(values(1:n),1,[]);
t = reshape(values(n+1:end),1,[]);
end
