function plan = partitionPlan(camera,observed,rgb)
% Recover a sheet from junctions throughout the interior. No row count,
% exterior assignment, common orientation or equal area is required.
plan = [];
edge = jigsaw_auto.assembly.partitionEdges(camera,observed,rgb);
if isempty(edge)
    return
end
[pair,rim] = jigsaw_auto.assembly.junctionEvidence(edge);
[position,spin] = synchronize(camera,edge,pair);
if isempty(position)
    return
end
% The four outer directions coincide in the fourth harmonic. Locate
% the dominant peak first to reject unmatched sides in other directions.
votes = (edge.unit.*spin(edge.owner)).^4;
mass = edge.span.*rim;
bins = exp(2i*pi*(0:89)/90);
[~,peak] = max(mass.'*exp(-.5*(abs(votes-bins)/.29).^2));
weight = mass.*exp(-.5*(abs(votes-bins(peak))/.55).^2);
axis = exp(.25i*angle(weight.'*votes));
spin = spin/axis;
position = position*(camera.pitch/axis);
owner = observed.owner;
q = position(owner)+spin(owner).*(observed.ray-camera.center(owner));
% Trim isolated crossings before the common continuous fit.
left = jigsaw_auto.assembly.qtl(real(q),.01);
top = jigsaw_auto.assembly.qtl(imag(q),.01);
width = jigsaw_auto.assembly.qtl(real(q),.99)-left;
height = jigsaw_auto.assembly.qtl(imag(q),.99)-top;
if min(width,height)<camera.pitch
    return
end
shift = position-spin.*camera.center-complex(left,top);
plan = struct('shift',shift,'spin',spin,'width',width,'height',height);
end

function [position,spin] = synchronize(camera,edge,pair)
% A match gives two complex equations, for coincident midpoints and
% opposite tangents. Keep competing motions from either side of a seam.
n = numel(camera.center);
m = numel(edge.span);
[~,order] = sort(pair,2,'descend');
selected = false(m);
selected((1:m).'+m*(order(:,1:6)-1)) = true;
[i,j] = find((selected | selected.') & edge.owner<edge.owner.');
a = edge.owner(i);
b = edge.owner(j);
local = (edge.mid-camera.center(edge.owner))/camera.pitch;
rows = numel(i);
first = (1:rows).'+rows*(a-1);
second = (1:rows).'+rows*(b-1);
incidence = zeros(rows,n);
incidence(first) = 1;
incidence(second) = -1;
mid = zeros(rows,n);
mid(first) = local(i);
mid(second) = -local(j);
rotation = incidence;
rotation(first) = -edge.unit(i)./edge.unit(j);
% Express a unit of angular error as the displacement near a corner.
rotation = .65*rotation;
extent = min(1,min(edge.span(i),edge.span(j))/.6);
prior = pair(i+m*(j-1)).^1.7.*extent.^.6;
weight = prior;
% Fix the first pose to remove free translation and rotation. Solve
% rotations first, then the coupled system, projecting onto unit turns.
position = zeros(n,1);
spin = ones(n,1);
translation = incidence(:,2:n);
design = [translation mid(:,2:n)];
angles = n:2*n-2;
steps = 12;
for step=0:steps-1
    gram = 1e-10*eye(2*n-2);
    rhs = zeros(2*n-2,1);
    if step>0
        weighted = design'.*weight.';
        gram = gram+weighted*design;
        rhs = -weighted*mid(:,1);
        % Gradually penalize scale drift in the relaxed rotations.
        damping = .15*(step/steps)*real(diag(gram(1:n-1,1:n-1)));
        gram(angles,angles) = gram(angles,angles)+diag(damping);
        rhs(angles) = rhs(angles)+damping.*spin(2:n);
    end
    weighted = rotation(:,2:n)'.*weight.';
    gram(angles,angles) = gram(angles,angles)+weighted*rotation(:,2:n);
    rhs(angles) = rhs(angles)-weighted*rotation(:,1);
    solution = gram\rhs;
    turn = solution(angles);
    if any(abs(turn)<eps)
        position = [];
        return
    end
    spin(2:n) = turn./abs(turn);
    weighted = translation.'.*weight.';
    position(2:n) = (weighted*translation+1e-10*eye(n-1))\(-weighted*(mid*spin));
    % Anneal a robust loss from a whole piece to the expected coarse
    % localization error. The final point-to-line fit works in pixels.
    residual = abs(incidence*position+mid*spin).^2+abs(rotation*spin).^2;
    radius = 1.3*(.14/1.3)^(step/(steps-1));
    weight = prior./(1+residual/radius^2).^2;
end
end
