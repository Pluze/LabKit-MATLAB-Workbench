function s=transportSweat(r,m,potential,contact,anodeSource,thicknessMM,concentrationWtPct,collectionMin,progress)
% Carbachol transport and reference scenarios for eccrine secretion.
% Free drug in interstitial fluid: mol/m³ = mmol/L. Time integration: seconds.
validateattributes(thicknessMM,{'double'},{'real','scalar','finite','nonnegative'});
validateattributes(concentrationWtPct,{'double'},{'real','scalar','finite','>=',0,'<=',100});
[seconds,rateIndex,startSec,collectionEnd]=iontophoresis_design.analysis.sweatTimeGrid(r,collectionMin);
removeGel=isfield(r,"gelAfterPulse") && r.gelAfterPulse=="Remove";
faraday=96485;
chlorideMGMol=182650;
wetGelDensityMGPerUL=1; % Approximate density of aqueous agarose.
% Permanent-cation proxy: measured TEA log10(Kp [cm/s]) = -7.84,
% reported by Zhang et al. (2012), DOI 10.1002/jps.23086.
passivePermeability=0.01*10^(-7.84);
gelVolume=contact*r.step^2*thicknessMM;
inventory=gelVolume*wetGelDensityMGPerUL*(concentrationWtPct/100)/chlorideMGMol;
loaded=sum(inventory,"all");
if ~isfinite(loaded) || ~isfinite(sum(gelVolume,"all"))
    error("iontophoresis:GelRange","The gel inventory is too large.");
end

% Literature scenarios, not bounds or coefficients specific to this gel.
% Uptake: Simmers 2018 (estimated 0.30); Mudry 2007 Table 2 (porcine 0.46).
fraction=[0.30 0.46];
% Buceta et al. Table 1 (healthy volunteers), DOI 10.1111/j.1365-2125.1985.tb02719.x.
% Use the equal-size healthy groups' mean injection ED50 (62 and 38 µmol/L)
% as a shared proxy for local fluid. The study found no significant ED50 difference.
halfRecruitmentMMolL=0.050;
% Taylor and Machado-Moreira 2013 Table 1: anatomical volar forearm count.
anatomicalPoresPerCM2=159;
% Simmers 2018 Fig. 4: approximate central 50% of initial flow per active
% gland at the full reference dose. This is a secretion scale, not a
% measured saturation or a bound on individual flow.
referenceRateNLMinPerGland=[6.5 12.5];
referenceRateDensity=anatomicalPoresPerCM2.*referenceRateNLMinPerGland/1000;

% Carbamoylcholine aqueous mobility measured by capillary electrophoresis
% (Mudry et al., Table 2, DOI 10.1016/j.jconrel.2007.07.004).
% For the monovalent cation the Nernst–Einstein relation gives D = u RT/F.
% This is a free-water reference; tissue tortuosity is not measured here.
aqueousMobilityM2PerVS=2.72e-8;
thermalVoltage=8.314*293.15/faraday;
diffusion=aqueousMobilityM2PerVS*thermalVoltage;
% Cho Methods and SI Eqs. 2-3 assume the same uniform first-order loss
% during and after stimulation. This is not a measured skin half-life.
clearance=0.05/60;
% Dermal interstitial fluid is about 40% by volume (Groenendaal et al. Table 2,
% DOI 10.1177/193229681000400502). Treat it as a uniform mobile phase.
% Scale both storage and effective conductance so the bulk diffusivity is
% preserved and the solved concentration is per litre of mobile fluid.
mobileFraction=0.40;
fluidVolume=mobileFraction*m.mass;
glandWeight=r.anatomy.glandWeight(:);
glandWeight=glandWeight/sum(glandWeight);
glandLayers=find(glandWeight>0);
% Linear depth interpolation at the overlap midpoint averages concentration
% only over tissue in the coil band. Mesh corners 1:4 are the upper face.
depth=r.anatomy.glandDepthFraction(:);
glandCorners=[repmat(1-depth,1,4) repmat(depth,1,4)]/4;

stop=seconds(end);
requestedFrames=unique([linspace(0,stop,9) r.duration]);
[~,frameIndex]=min(abs(seconds(:)-requestedFrames),[],1);
frameIndex=unique(frameIndex);
[ny,nx,nz]=size(r.potential);
frames=zeros(ny,nx,nz,numel(frameIndex),2,"single");
rates=zeros(ny,nx,numel(rateIndex),2,"single");
c=zeros(m.n,2);
faceCurrent=reshape(full(sum(anodeSource,1)),ny,nx);
currentDose=zeros(numel(seconds),2);
passiveDose=zeros(numel(seconds),2);
clearanceLost=zeros(1,2);
matrix=[];
preconditioner=[];
lastStep=NaN;
explicitShare=[];
dosing=inventory>0;
drivenFaces=dosing & faceCurrent>0;
hasDrive=r.duration>0 && any(drivenFaces(:));
faceCurrent=faceCurrent(drivenFaces);
sourceRate=faceCurrent/faraday;
anodeSource=anodeSource(:,drivenFaces(:));
wasOn=hasDrive;
transporting=any(dosing,"all");
if transporting
    operator=transportOperator(potential*double(wasOn));
    maxExitRate=max(-full(diag(operator))./fluidVolume);
    remaining=repmat(inventory,1,1,2);
    donorVolumeM3=gelVolume*1e-9;
    topNodes=1:(ny+1)*(nx+1);
end
lastProgress=59;
for k=2:numel(seconds)
    dt=seconds(k)-seconds(k-1);
    on=hasDrive && seconds(k)<=r.duration;
    if transporting
        % Half the centered flux leaves explicitly. Subdivide the driven
        % interval until no node exports more than its inventory, keeping
        % the observation times and the exact switch-off time unchanged.
        steps=1;
        if on
            steps=max(1,ceil(dt*maxExitRate/2));
            dt=dt/steps;
        end
        if on~=wasOn
            if ~on, operator=transportOperator(zeros(m.n,1)); end
            lastStep=NaN;
        end
        if isnan(lastStep) || abs(dt-lastStep)>32*eps(max(dt,abs(lastStep)))
            % Uniform loss commutes with transport of the existing drug.
            % Average survival over uniform entry during this step.
            lost=-expm1(-dt*clearance);
            entrySurvival=lost/(dt*clearance);
            % Center transport in time where possible. Limit each outgoing
            % column so its explicit flux cannot spend more drug than the
            % node holds. The remaining share uses the new concentration.
            % Both flux matrices have zero column sums. Leave roundoff room
            % at the positivity limit, including on very fine meshes.
            exitRatio=-dt*full(diag(operator))./fluidVolume;
            explicitShare=min(0.5,(1-16*eps)./max(exitRatio,1));
            implicitTime=spdiags(dt*(1-explicitShare),0,m.n,m.n);
            matrix=spdiags(fluidVolume,0,m.n,m.n)-operator*implicitTime;
            preconditioner=spdiags(diag(matrix),0,m.n,m.n);
            lastStep=dt;
        end
        % Freeze the tissue-face concentration over the step and integrate
        % finite-reservoir release down the inward concentration gradient.
        % The time grid includes the exact pulse end, even at zero current.
        passiveFraction=0;
        if ~removeGel || seconds(k)<=r.duration
            passiveFraction=-expm1(-passivePermeability*dt/(thicknessMM/1000));
        end
        for q=1:2
            for substep=1:steps
                gel=remaining(:,:,q);
                % With competing ion conductance held fixed, the odds of drug
                % carrying charge are proportional to the remaining donor concentration.
                electrical=zeros(ny,nx);
                if on
                    available=gel(drivenFaces);
                    chargeMoles=sourceRate*dt;
                    competing=inventory(drivenFaces)*((1-fraction(q))/fraction(q));
                    electrical(drivenFaces)=electricalRelease(available,competing,chargeMoles);
                end
                gel=gel-electrical;
                surface=reshape(m.areaShare'*c(topNodes,q),ny,nx);
                passive=passiveFraction*max(0,gel-surface.*donorVolumeM3);
                remaining(:,:,q)=gel-passive;
                currentDose(k,q)=currentDose(k,q)+sum(electrical,"all");
                passiveDose(k,q)=passiveDose(k,q)+sum(passive,"all");
                entry=m.areaShare*passive(:);
                if on
                    % Allocate face dose (mol) using its FEM currents (A).
                    molPerAmp=electrical(drivenFaces)./faceCurrent;
                    entry=entry+anodeSource*molPerAmp;
                end
                rhs=fluidVolume.*c(:,q);
                clearanceLost(q)=clearanceLost(q)+lost*sum(rhs)+ ...
                    (1-entrySurvival)*sum(entry);
                rhs=(1-lost)*(rhs+dt*(operator*(explicitShare.*c(:,q))));
                rhs(topNodes)=rhs(topNodes)+entrySurvival*entry;
                if any(rhs)
                    % Scale the RHS so small inventories retain relative accuracy.
                    scale=norm(rhs);
                    [next,flag]=bicgstab(matrix,rhs/scale,1e-9,500,preconditioner,[],c(:,q)/scale);
                    if flag~=0 && norm(matrix*next-rhs/scale)>1e-8
                        error("iontophoresis:TransportConvergence","Carbachol transport did not converge. Try a coarser grid.");
                    end
                    c(:,q)=max(0,next*scale);
                end
            end
            if k>=rateIndex(1) && k<=rateIndex(end)
                % Average recruited gland fractions across the gland band.
                % A small volume at high concentration does not activate the
                % whole depth interval.
                activation=zeros(ny,nx);
                for z=glandLayers(:).'
                    layer=reshape(cellConcentration(c(:,q),z,glandCorners(z,:)),ny,nx);
                    recruited=layer./(halfRecruitmentMMolL+layer);
                    activation=activation+glandWeight(z)*recruited;
                end
                rates(:,:,k-rateIndex(1)+1,q)=single(referenceRateDensity(q)*activation);
            end
            frame=find(frameIndex==k,1);
            if ~isempty(frame)
                for z=1:nz
                    frames(:,:,z,frame,q)=reshape(cellConcentration(c(:,q),z,m.weights),ny,nx);
                end
            end
        end
        wasOn=on;
    end
    percent=floor(60+39*seconds(k)/stop);
    if percent~=lastProgress
        progress(percent,"Solving carbachol transport and secretion");
        lastProgress=percent;
    end
end
retained=fluidVolume'*c;
currentDose=cumsum(currentDose,1)*chlorideMGMol;
passiveDose=cumsum(passiveDose,1)*chlorideMGMol;
delivered=(currentDose(end,:)+passiveDose(end,:))/chlorideMGMol;
if any(abs(retained+clearanceLost-delivered)>1e-5*max(delivered,eps))
    error("iontophoresis:TransportBalance","The drug mass balance did not converge.");
end
% Clip the piecewise-linear secretion trace without changing transport steps.
rateSeconds=seconds(rateIndex);
% Read both endpoints before writing either. A short window can lie
% entirely between the same two samples. Round once to single precision.
clipEnd=collectionEnd<rateSeconds(end);
if clipEnd
    beta=(collectionEnd-rateSeconds(end-1))/(rateSeconds(end)-rateSeconds(end-1));
    lastRate=(1-beta)*double(rates(:,:,end-1,:))+beta*double(rates(:,:,end,:));
end
if startSec>rateSeconds(1)
    alpha=(startSec-rateSeconds(1))/(rateSeconds(2)-rateSeconds(1));
    rates(:,:,1,:)=(1-alpha)*double(rates(:,:,1,:))+alpha*double(rates(:,:,2,:));
    rateSeconds(1)=startSec;
end
if clipEnd
    rates(:,:,end,:)=lastRate;
    rateSeconds(end)=collectionEnd;
end
s=struct("rateDensity",rates,"timeMin",rateSeconds'/60, ...
    "anatomicalPoresPerCM2",anatomicalPoresPerCM2, ...
    "referenceRateNLMinPerGland",referenceRateNLMinPerGland, ...
    "frameMin",seconds(frameIndex)/60,"frames",frames, ...
    "maxConcentration",double(max(frames,[],"all")), ...
    "gelVolumeUL",sum(gelVolume,"all"),"loadedMG",loaded*chlorideMGMol, ...
    "deliveredMG",delivered*chlorideMGMol,"retainedMG",retained*chlorideMGMol, ...
    "doseTimeMin",seconds'/60,"currentDoseMG",currentDose,"passiveDoseMG",passiveDose, ...
    "clearedMG",clearanceLost*chlorideMGMol);

    function A=transportOperator(u)
        a=m.left;
        b=m.right;
        drop=(u(b)-u(a))/thermalVoltage;
        left=mobileFraction*diffusion*m.g.*bernoulli(drop);
        right=mobileFraction*diffusion*m.g.*bernoulli(-drop);
        A=sparse([a;b;a;b],[a;a;b;b],[-left;left;right;-right],m.n,m.n);
    end
    function values=cellConcentration(values,z,weights)
        ids=m.base((z-1)*ny*nx+(1:ny*nx));
        values=values(ids(:)+m.offset')*weights';
    end
end

function value=bernoulli(x)
% Exponentially fitted drift-diffusion flux, with its continuous zero limit.
value=ones(size(x));
nonzero=abs(x)>1e-8;
value(nonzero)=x(nonzero)./expm1(x(nonzero));
end

function released=electricalRelease(available,competing,chargeMoles)
% Integrate dE/dQ=(G-E)/(K+G-E) with G available and K competing.
% For u=E/G, solve u=1-exp((G*u-Q)/K) from the initial-share upper bound.
u=min(1,chargeMoles./(available+competing));
% Both scenarios have G/K <= 0.46/0.54. On this interval the Newton
% error is at most 0.37 times the previous squared error, so six steps
% reduce an initial unit error below double precision.
for iteration=1:6
    change=expm1((available.*u-chargeMoles)./competing);
    u=u-(u+change)./(1+(available./competing).*(1+change));
end
released=available.*u;
end
