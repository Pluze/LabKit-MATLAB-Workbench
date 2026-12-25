function links = fragmentCandidates(images,masks,scales,matchable,divisors,localOnly)
% Measure contour-window similarities without selecting a global layout.
% Divisors give window lengths as fractions of the shorter perimeter.
% The default fifth-perimeter window balances local uniqueness and support.
% Local fits keep the measured window intact. Their tangential offset
% needs independent support before it can change a photographed layout.
if nargin<6
    localOnly = false;
end
n = numel(images);
contours=cell(n,1);colors=contours;
for k=1:n
    if matchable(k)
        [contours{k},colors{k}]=outline(masks{k},images{k});
    end
end
% Evaluate opposed contour windows, with longer and more distinctive cuts
% favored over coincidental short straight contacts.
links=zeros(6*n*(n-1)*numel(divisors),7);count=0;
for i=1:n
    if ~matchable(i),continue,end
    for j=i+1:n
        if ~matchable(j),continue,end
        match=scaledContacts(contours{i},contours{j},colors{i},colors{j},n==2,scales,divisors,localOnly);
        % A pair alone has no independent closure to constrain a turn
        % near the end of a straight seam. Preserve its measured window.
        if localOnly && n>=3 && n<16
            match = refineArcs(match,contours{i},contours{j},colors{i},colors{j});
        end
        links(count+(1:size(match,1)),:)=[repmat([i j],size(match,1),1) match];
        count=count+size(match,1);
    end
end
links=sortrows(links(1:count,:),3);
end

function [z,color]=outline(mask,image)
z = jigsaw_auto.assembly.cutOutline(mask);
% Smooth pixel steps before measuring arc length.
span=max(2,round(numel(z)/160));
z=movmean([z(end-span+1:end) z z(1:span)],2*span+1);
z=z(span+1:end-span);
z=[z z(1)];
distance=[0 cumsum(abs(diff(z)))];
z=interp1(distance,z,0:1:distance(end)-1);
tangent=circshift(z,-3)-circshift(z,3);
sample=z+1i*max(2,span)*tangent./max(abs(tangent),eps);
x=max(1,min(size(mask,2),round(real(sample))));
y=max(1,min(size(mask,1),round(imag(sample))));
rgb=reshape(image,[],3);
color=rgb(y+(x-1)*size(mask,1),:);
end

function matches=scaledContacts(a,b,ca,cb,isolatedPair,scales,divisors,localOnly)
% A photo may sample a cut more densely than its neighbor. Search reciprocal
% scale steps in arc length, retaining the same number of proposals per pair.
% Normalize large scans to a similar sample density. Preserve the
% similarity transform in original coordinates when returning candidates.
stride=max(1,round(min(numel(a),numel(b))/400));
a=a(1:stride:end)/stride;
b=b(1:stride:end)/stride;
ca=ca(1:stride:end,:);
cb=cb(1:stride:end,:);
pool=cell(numel(scales),1);
for index=1:numel(scales)
    scale=scales(index);
    sites=1:1/scale:numel(b);
    sampled=interp1(1:numel(b),b,sites);
    windows=cell(numel(divisors),1);
    for window=1:numel(divisors)
        windows{window}=contacts(a,scale*sampled,ca,cb(round(sites),:),divisors(window),localOnly);
    end
    candidate=vertcat(windows{:});
    if isempty(candidate)
        continue
    end
    % Favor native resolution within the contour quantization error.
    candidate(:,1)=candidate(:,1)+abs(log(scale));
    candidate(:,2:3)=scale*candidate(:,2:3);
    pool{index}=candidate;
end
matches=vertcat(pool{:});
if isempty(matches)
    matches=zeros(0,5);
    return
end
matches=sortrows(matches,1);
matches=matches(1:min(12*numel(divisors),end),:);
% Two pieces have no other contact to constrain scale. For larger
% assemblies preserve the measurements until the joint fit.
if isolatedPair && ~localOnly
    matches=refit(matches,a,b);
end
matches(:,4:5)=stride*matches(:,4:5);
end

function matches=contacts(a,b,ca,cb,divisor,localOnly)
matches=zeros(0,5);
% Sample overlapping windows in pixel arc length. Only the primary
% measurements need curvature to constrain tangential displacement.
width=min(200,floor(min(numel(a),numel(b))/divisor));
if width<12,return,end
stride=max(1,ceil(max(numel(a),numel(b))/450));
ia=mod((0:stride:numel(a)-1)+(0:width)',numel(a))+1;
ib=mod((0:stride:numel(b)-1)-(0:width)',numel(b))+1;
A=a(ia);B=b(ib);
ma=mean(A);mb=mean(B);
A=A-ma;B=B-mb;
cross=B'*A;
error2=max(0,sum(abs(B).^2)' + sum(abs(A).^2)-2*abs(cross))/(width+1);
color=zeros(size(error2));
for c=1:3
    X=reshape(ca(ia(:),c),size(ia));Y=reshape(cb(ib(:),c),size(ib));
    color=color+(sum(Y.^2)'+sum(X.^2)-2*Y'*X)/(3*(width+1));
end
score = sqrt(error2)+8*sqrt(max(0,color));
score(error2>4 | color>.045) = inf;
straightPenalty = 2;
if localOnly
    % Charge the full straight-edge ambiguity penalty. Extending a short
    % seam past a corner can pull the rotation toward an unrelated side.
    score = score+straightPenalty;
else
    bendA = abs(A(round(end/2),:)-(A(1,:)+A(end,:))/2);
    bendB = abs(B(round(end/2),:)-(B(1,:)+B(end,:))/2);
    bend = min(bendA,bendB');
    score = score+straightPenalty./(1+bend);
    score(bend<max(1.5,width*.035)) = inf;
end
matches=zeros(12,5);count=0;
for k=1:12
    [cost,index]=min(score(:));
    if ~isfinite(cost),break,end
    [j,i]=ind2sub(size(score),index);
    angle=cross(index)/abs(cross(index));
    offset=ma(i)-angle*mb(j);
    if ~localOnly
        % Extend a promising fit in both directions while the boundaries agree.
        run=-width:2*width;
        u=a(mod(ia(1,i)-1+run,numel(a))+1);
        v=b(mod(ib(1,j)-1-run,numel(b))+1);
        support=abs(u-angle*v-offset)<2;
        if nnz(support)>width
            u=u(support);v=v(support);
            corr=sum(conj(v-mean(v)).*(u-mean(u)));
            angle=corr/abs(corr);
            offset=mean(u)-angle*mean(v);
            cost=cost*width/nnz(support);
        end
    end
    count=count+1;
    matches(count,:)=[cost real(angle) imag(angle) real(offset) imag(offset)];
    radius=ceil(width/(4*stride));
    score(max(1,j-radius):min(end,j+radius),max(1,i-radius):min(end,i+radius))=inf;
end
matches=matches(1:count,:);
end

function matches = refit(matches,a,b)
% Project nearby opposed contours onto their normals. Along-edge nearest
% pixels are ambiguous on smooth sections, normal distances are informative.
tangent = circshift(a,-3)-circshift(a,3);
normal = 1i*tangent./max(abs(tangent),eps);
for k=1:size(matches,1)
    initial = complex(matches(k,2),matches(k,3));
    spin = initial;
    offset = complex(matches(k,4),matches(k,5));
    placed = b*spin+offset;
    [distance,nearest] = min(abs(a(:)-placed),[],1);
    take = find(distance<4);
    % Short arcs cannot constrain a free scale reliably. Require more
    % than the search window (one fifth of the smaller perimeter).
    minimumSupport = max(28,ceil(min(numel(a),numel(b))/4));
    if numel(take)<minimumSupport
        continue
    end
    around = mod(nearest(take)-1+(-5:5)',numel(a))+1;
    for step=1:4
        placed = b(take)*spin+offset;
        [distance,index] = min(abs(a(around)-placed),[],1);
        ids = around(index+(0:numel(index)-1)*size(around,1));
        inlier = distance<3;
        if nnz(inlier)<minimumSupport
            break
        end
        unitNormal = normal(ids(inlier)).';
        source = b(take(inlier)).';
        target = a(ids(inlier)).';
        z = conj(unitNormal).*source;
        design = [real(z) -imag(z) real(unitNormal) imag(unitNormal)];
        if rank(design)<4
            break
        end
        fit = design\real(conj(unitNormal).*target);
        candidate = complex(fit(1),fit(2));
        move = complex(fit(3),fit(4));
        if abs(candidate/initial-1)>.08 || abs(move-offset)>12
            break
        end
        spin = candidate;
        offset = move;
    end
    matches(k,2:5) = [real(spin) imag(spin) real(offset) imag(offset)];
end
end


function matches = refineArcs(matches,a,b,ca,cb)
% Recompute opposing normals after each bounded rigid correction. Weight
% by normal residual so the last few pixels across a corner cannot steer
% a whole seam. The source window fixes unconstrained tangential motion.
ta = circshift(a,-3)-circshift(a,3);
tb = circshift(b,-3)-circshift(b,3);
na = 1i*ta./max(abs(ta),eps);
nb = 1i*tb./max(abs(tb),eps);
band = 2; % Two raster boundaries, each uncertain by about a pixel.
minimum = 12; % Same support as the shortest measured arc.
for k=1:size(matches,1)
    spin = complex(matches(k,2),matches(k,3));
    offset = complex(matches(k,4),matches(k,5));
    initial = spin*b+offset;
    windowCost = matches(k,1);
    for pass=1:3
        placed = spin*b+offset;
        [distance,index] = min(abs(a(:)-placed),[],1);
        use = distance<band & real(na(index).*conj(spin*nb))<-.7;
        if nnz(use)<minimum
            break
        end
        ids = index(use);
        source = placed(use);
        pivot = mean(source);
        direction = na(ids)-spin*nb(use);
        direction = direction./abs(direction);
        delta = real(conj(direction).*(a(ids)-source)).';
        % Subpixel scatter within half a pixel needs no outlier model.
        excess = max(0,abs(delta)-.5);
        weight = 1./sqrt(1+excess.^2);
        arm = max(abs(source-pivot));
        rows = [real(direction);imag(direction);real(conj(direction).*1i.*(source-pivot))].';
        move = [rows.*weight;diag([1 1 arm])]\[delta.*weight;zeros(3,1)];
        step = complex(move(1),move(2));
        turn = exp(1i*move(3));
        next = pivot+step+turn*(source-pivot);
        if max(abs(next-initial(use)))>band
            break
        end
        spin = turn*spin;
        offset = pivot+step+turn*(offset-pivot);
        % Subtract the per-channel exposure offset only when measuring
        % texture variation. Retain absolute color in the window cost.
        color = ca(ids,:)-cb(use,:);
        variation = color-mean(color,1);
        % Use the same eight-pixel RGB scale as the initial matcher.
        mismatch = sqrt(mean((delta-rows*move).^2))+8*sqrt(mean(variation(:).^2));
        support = sum(weight.^2);
        % Score the original measurement once, irrespective of pass count.
        cost = (windowCost+mismatch)*minimum/support;
        matches(k,:) = [cost real(spin) imag(spin) real(offset) imag(offset)];
        if abs(step)+arm*abs(move(3))<.25
            break
        end
    end
end
end
