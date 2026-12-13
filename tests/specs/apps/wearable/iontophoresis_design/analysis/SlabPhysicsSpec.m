classdef SlabPhysicsSpec < matlab.unittest.TestCase
    methods (Test,TestTags={'Contract:scientific','Env:headless'})
        function comparesInletTimeCourses(tc)
            r=struct('x',0:3,'y',0:2,'step',1);
            r.sweat=struct('timeMin',[0;2],'referenceRateNLMinPerGland',[6.5 12.5]);
            r.sweat.rateDensity=repmat(reshape([1 0 0 1 0 1 0 0],[1 4 2]),[3 1 1 2]);
            ref=iontophoresis_design.analysis.inletSweat(r,[0 1],1);
            metric="Rate match to P";
            field=iontophoresis_design.analysis.inletSweatMap(r,1,1,metric,ref);
            line=iontophoresis_design.analysis.inletSection(r,[(0:3)' ones(4,1)],1,1,metric,ref);
            tc.verifyEqual(field(2,:),[100 50 0 100],AbsTol=1e-10);
            tc.verifyEqual(line,field(2,:)',AbsTol=1e-10);
            dry=iontophoresis_design.analysis.inletSweat(r,[2 1],1);
            tc.verifyTrue(all(isnan(iontophoresis_design.analysis.inletSweatMap(r,1,1,metric,dry)),"all"));
        end
        function inletRespectsContactHolesAndTangency(tc)
            square=@(a) polyshape(a*[-1 1 1 -1],a*[-1 -1 1 1]);
            ring=subtract(square(4),square(2));
            pads=struct("shape",{ring,translate(square(1),[12 0])});
            tc.verifyEqual(iontophoresis_design.analysis.inletContactClearance(pads,[0 0],2),0);
            tc.verifyLessThan(iontophoresis_design.analysis.inletContactClearance(pads,[0.1 0],2),0);
            tc.verifyLessThan(iontophoresis_design.analysis.inletContactClearance(pads,[12 0],0.1),0);
            tc.verifyEqual(iontophoresis_design.analysis.inletContactClearance(pads,[5 5],1.4), ...
                sqrt(2)-1.4,AbsTol=1e-12);
            tc.verifyLessThan(iontophoresis_design.analysis.inletContactClearance(pads,[5 5],1.5),0);
            tc.verifyEqual(iontophoresis_design.analysis.inletContactClearance(pads,[10 0],0.5),0.5);
            tc.verifyEqual(iontophoresis_design.analysis.inletContactClearance(pads,[0 0],1.5),0.5);
        end

        function weakestInletWindowFollowsTheContinuousTrace(tc)
            % The V trace is centered at 12 min. Its minimum window starts
            % between samples and encloses two triangles of area 12.5 each.
            x=struct("timeMin",[5;12;21],"rate",[7 16;0 9;9 0],"meanRate",[65/16 8]);
            [rate,start,span]=iontophoresis_design.analysis.lowestInletRate(x);
            tc.verifyEqual(span,10);
            tc.verifyEqual(start,[7 11],AbsTol=1e-12);
            tc.verifyEqual(rate,[2.5 5],AbsTol=1e-12);
            % A short collection cannot borrow time outside its interval.
            x=struct("timeMin",[5;9],"rate",[0 2;3 2],"meanRate",[1.5 2]);
            [rate,start,span]=iontophoresis_design.analysis.lowestInletRate(x);
            tc.verifyEqual([rate start span],[1.5 2 5 5 4]);
            % A large early peak must not erase a small tail by cancellation.
            x=struct("timeMin",[0;1;11],"rate",[1e20 0;1 0;1 0],"meanRate",[5e19/11 0]);
            [rate,start]=iontophoresis_design.analysis.lowestInletRate(x);
            tc.verifyEqual(rate,[1 0]);
            tc.verifyEqual(start,[1 0]);
        end
        function circularInletIncludesTangencies(tc)
            h=0.3;
            x=((1:80)-40.5)*h;
            r=struct("step",h,"x",x,"y",x+1600);
            r.sweat=struct("rateDensity",ones(80,80,3,2,"single"),"timeMin",[0;1;2], ...
                "referenceRateNLMinPerGland",[6.5 12.5]);
            diameter=5*h;
            map=iontophoresis_design.analysis.inletSweatMap(r,diameter,1,"Collected sweat volume");
            expected=false(80);
            expected(3:78,3:78)=true;
            tc.verifyEqual(isfinite(map),expected);
            centre=[x(3) r.y(78)];
            inlet=iontophoresis_design.analysis.inletSweat(r,centre,diameter);
            tc.verifyEqual(inlet.volume(end,1),2*pi*(diameter/20)^2,AbsTol=1e-12);
            tc.verifyEqual(map(78,3),inlet.volume(end,1),AbsTol=1e-12);
            tc.verifyEmpty(iontophoresis_design.analysis.inletSweat(r,centre-[1e-6 0],diameter));
        end
        function sectionIntegratesBeforeTakingPeak(tc)
            r=struct("step",1,"x",0:4,"y",0:4);
            density=zeros(5,5,3);
            density(3,2,1)=1;
            density(3,3,3)=1;
            r.sweat=struct("timeMin",[0;1;3],"rateDensity",cat(4,density,2*density), ...
                "referenceRateNLMinPerGland",[6.5 12.5]);
            points=[1.5 2;1.25 2];
            for scenario=1:2
                peak=iontophoresis_design.analysis.inletSection(r,points,1,scenario,"Peak sweat rate");
                volume=iontophoresis_design.analysis.inletSection(r,points,1,scenario,"Collected sweat volume");
                % Only half of the disk secretes at either peak time.
                tc.verifyEqual(peak(1),scenario*pi/800,AbsTol=1e-12);
                for j=1:size(points,1)
                    probe=iontophoresis_design.analysis.inletSweat(r,points(j,:),1);
                    tc.verifyEqual(peak(j),probe.peak(scenario),AbsTol=1e-12);
                    tc.verifyEqual(volume(j),probe.volume(end,scenario),AbsTol=1e-12);
                end
            end
        end
        function sweatFieldsAgreeWithSingleInlet(tc)
            r=struct("step",0.5,"x",0:.5:6,"y",0:.5:5);
            spatial=reshape(1:143,11,13);
            rate=cat(3,zeros(11,13),spatial,fliplr(spatial)/2);
            r.sweat=struct("rateDensity",cat(4,rate,2*rate),"timeMin",[0;1;2], ...
                "referenceRateNLMinPerGland",[6.5 12.5]);
            % The solver stores single frames. Irregular sample spacing
            % must still give the same trapezoidal integral at P and on the map.
            r.sweat.rateDensity=single(r.sweat.rateDensity/7);
            r.sweat.timeMin=[0;.25;2.1];
            diameterMM=2.2;
            map=iontophoresis_design.analysis.inletSweatMap(r,diameterMM,1,"Peak sweat rate");
            volume=iontophoresis_design.analysis.inletSweatMap(r,diameterMM,1,"Collected sweat volume");
            tc.verifyTrue(isnan(map(1,1)));
            for xy=[4 5;7 6;10 8]'
                inlet=iontophoresis_design.analysis.inletSweat(r,[r.x(xy(1)),r.y(xy(2))],diameterMM);
                tc.verifyEqual(map(xy(2),xy(1)),inlet.peak(1),AbsTol=1e-12);
                tc.verifyEqual(volume(xy(2),xy(1)),inlet.volume(end,1),AbsTol=1e-12);
            end
            edge=r.x(1)+(diameterMM-r.step)/2;
            points=[edge 2;edge-1e-6 2;3 2];
            atEdge=iontophoresis_design.analysis.inletSweat(r,points(1,:),diameterMM);
            section=iontophoresis_design.analysis.inletSection(r,points,diameterMM,1,"Peak sweat rate");
            tc.verifyEqual(section([1 3]),[atEdge.peak(1);map(5,7)],AbsTol=1e-12);
            tc.verifyTrue(isnan(section(2)));
            section=iontophoresis_design.analysis.inletSection(r,points,diameterMM,1,"Collected sweat volume");
            tc.verifyEqual(section(1),atEdge.volume(end,1),AbsTol=1e-12);
            tc.verifyTrue(isnan(section(2)));
            tooLarge=iontophoresis_design.analysis.inletSweatMap(r,20,1,"Peak sweat rate");
            tc.verifyTrue(all(isnan(tooLarge),"all"));
            r.step=0.1;
            r.x=(0:79)*r.step;
            r.y=r.x;
            % Uniform fields integrate to area times recruitment. Different
            % peak times and rates expose shared-index or unit mistakes.
            r.sweat.timeMin=[0;1;2];
            r.sweat.rateDensity=zeros(80,80,3,2);
            r.sweat.rateDensity(:,:,2,1)=.65;
            r.sweat.rateDensity(:,:,3,2)=.625;
            sample=iontophoresis_design.analysis.inletSweat(r,[3 3],1);
            tc.verifyEqual(sample.peakTime,[1 2]);
            tc.verifyEqual(sample.peakGlandEquivalents,pi*.05^2*[100 50],AbsTol=1e-12);
            r.sweat.rateDensity(:)=1;
            large=iontophoresis_design.analysis.inletSweatMap(r,6.8,1,"Peak sweat rate");
            tc.verifyEqual(large(40,40),pi*3.4^2/100,AbsTol=1e-12);
        end
        function transportBalancesFiniteInventoryAndContinuesAfterPulse(tc)
            r=struct("step",1,"x",1:6,"y",1:6,"duration",60, ...
                "potential",zeros(6,6,4),"normal",100*ones(6));
            r.anatomy=iontophoresis_design.analysis.skinAnatomy(0:4);
            r.sliceDepth=.5:3.5;
            tc.verifyThat(r.anatomy.labels(2),matlab.unittest.constraints.ContainsSubstring("Eccrine band"));
            tc.verifyEqual(r.anatomy.glandBand,[.731 1.431],AbsTol=1e-12);
            tc.verifyEqual(r.anatomy.glandWeight,[.269 .431 0 0],AbsTol=1e-12);
            m=uniformMesh(6,6,4,.001,.001);
            r.sweat=iontophoresis_design.analysis.transportSweat(r,m,zeros(m.n,1),ones(6),uniformFaceSource(m,r), ...
                1,.001,4,@(~,~) []);
            tc.verifyGreaterThan(min(r.sweat.deliveredMG),.999999*r.sweat.loadedMG);
            tc.verifyLessThanOrEqual(max(r.sweat.deliveredMG),r.sweat.loadedMG);
            tc.verifyEqual(r.sweat.deliveredMG,r.sweat.retainedMG+r.sweat.clearedMG,RelTol=1e-7);
            tc.verifyEqual(r.sweat.frameMin([1 end]),[0 4]);
            tc.verifyGreaterThan(max(r.sweat.frames(:,:,4,end,:),[],"all"),0);
            inlet=iontophoresis_design.analysis.inletSweat(r,[3.1 3.2],1.5);
            tc.verifyEqual(inlet.peakGlandEquivalents,inlet.peak*1000./[6.5 12.5],RelTol=1e-12);
            tc.verifyGreaterThan(min(inlet.volume(end,:)),0);
            tc.verifyGreaterThan(min(inlet.rate(end,:)),0);
            % Cell averages integrate to retained drug using the mobile fluid volume.
            fluidVolumeM3=0.40*(r.step*1e-3)^3;
            dissolvedMG=reshape(sum(double(r.sweat.frames(:,:,:,end,:)),[1 2 3]),1,2)*fluidVolumeM3*182650;
            tc.verifyEqual(dissolvedMG,r.sweat.retainedMG,RelTol=1e-7);
            tc.verifyEmpty(iontophoresis_design.analysis.inletSweat(r,[1 1],5));
            r.duration=15;
            % At this drive one charge equivalent passes per initially loaded
            % carbachol ion. Assume they all have equal donor volumes.
            r.normal(:)=(.00036/36/182650)*96485/(15*1e-6);
            s=iontophoresis_design.analysis.transportSweat(r,m,zeros(m.n,1),ones(6),uniformFaceSource(m,r), ...
                1,.001,.25,@(~,~) []);
            transferred=s.currentDoseMG(end,:)/s.loadedMG;
            % Independent integral of dQ/dE over one pulse. With one charge
            % equivalent Q/G0 = u - (K/G0)*log(1-u) must equal one.
            initialShare=[.30 .46];
            competition=(1-initialShare)./initialShare;
            chargeUsed=transferred-competition.*log1p(-transferred);
            tc.verifyEqual(chargeUsed,[1 1],AbsTol=1e-12);
            tc.verifyLessThan(transferred,initialShare);
            % A dilute charge dose should retain its initial share even
            % when subtracting two nearly equal inventories loses precision.
            r.normal=r.normal*1e-10;
            s=iontophoresis_design.analysis.transportSweat(r,m,zeros(m.n,1),ones(6),uniformFaceSource(m,r), ...
                1,.001,.25,@(~,~) []);
            tc.verifyEqual(s.currentDoseMG(end,:)/s.loadedMG,1e-10*initialShare,RelTol=1e-9);
            r.duration=60;
            r.normal(:)=0;
            s=iontophoresis_design.analysis.transportSweat(r,m,zeros(m.n,1),ones(6),uniformFaceSource(m,r), ...
                1,2,4,@(~,~) []);
            tc.verifyEqual(s.currentDoseMG,zeros(size(s.currentDoseMG)));
            tc.verifyEqual(s.deliveredMG,s.passiveDoseMG(end,:),AbsTol=1e-12);
            tc.verifyGreaterThan(min(s.deliveredMG),0);
            tc.verifyGreaterThan(max(s.rateDensity,[],"all"),single(0));
            tc.verifyEqual(s.frames(:,:,:,:,1),s.frames(:,:,:,:,2));
            tc.verifyEqual(s.deliveredMG,s.retainedMG+s.clearedMG,RelTol=1e-7);
            s=iontophoresis_design.analysis.transportSweat(r,m,zeros(m.n,1),ones(6),uniformFaceSource(m,r), ...
                1,0,4,@(~,~) []);
            tc.verifyEqual(s.deliveredMG,[0 0]);
            tc.verifyEqual(max(s.rateDensity,[],"all"),single(0));
        end
        function uniformSurfacePulseUsesConservativeTimeCentering(tc)
            % Two equal depth cells. The top-minus-bottom node mode has
            % decay rate 2D/dz^2. Uniform entry gives a constant plus this
            % mode in the two cell means. Check one and two centered steps.
            dz=1e-3;
            dt=15;
            diffusion=2.72e-8*8.314*293.15/96485;
            for h=[1e-3 1.2e-4]
                r=struct("step",h*1000,"duration",dt,"potential",zeros(2,2,2),"normal",ones(2));
                r.anatomy=iontophoresis_design.analysis.skinAnatomy(0:2);
                m=uniformMesh(2,2,2,h,dz);
                s=iontophoresis_design.analysis.transportSweat(r,m,zeros(m.n,1),ones(2), ...
                    uniformFaceSource(m,r),1,1,dt/60,@(~,~) []);
                exitRatio=dt*diffusion*(4/h^2+2/dz^2);
                tc.verifyEqual(s.doseTimeMin(:),[0;dt/60]);
                if exitRatio<=2
                    contrast=1/(1+dt*diffusion/dz^2);
                else
                    % Independently stop at the midpoint to recover the
                    % first input without assuming constant gel release.
                    tc.assertLessThan(exitRatio,4);
                    r.duration=dt/2;
                    mid=iontophoresis_design.analysis.transportSweat(r,m,zeros(m.n,1),ones(2), ...
                        uniformFaceSource(m,r),1,1,dt/120,@(~,~) []);
                    firstShare=mid.retainedMG.*exp(-.05*dt/120)./s.retainedMG;
                    z=dt/2*diffusion/dz^2;
                    contrast=reshape((1-firstShare*2*z/(1+z))/(1+z),1,1,1,1,2);
                end
                layers=double(s.frames(:,:,:,end,:));
                fraction=layers(:,:,2,:,:)./sum(layers,3);
                tc.verifyEqual(fraction,(1-contrast)./2.*ones(size(fraction)),AbsTol=1e-7);
                tc.verifyEqual(s.deliveredMG,s.retainedMG+s.clearedMG,RelTol=1e-7);
            end
        end
        function longerCollectionPreservesEarlyExposureAndSweat(tc)
            r=struct("step",1,"x",1:4,"y",1:4,"duration",65, ...
                "potential",zeros(4,4,3),"normal",10*ones(4));
            r.anatomy=iontophoresis_design.analysis.skinAnatomy(0:3);
            m=uniformMesh(4,4,3,.001,.001);
            short=iontophoresis_design.analysis.transportSweat(r,m,zeros(m.n,1),ones(4),uniformFaceSource(m,r), ...
                1,1,12.1,@(~,~) []);
            long=iontophoresis_design.analysis.transportSweat(r,m,zeros(m.n,1),ones(4),uniformFaceSource(m,r), ...
                1,1,190,@(~,~) []);
            % The short run adds a final partial step at 12.1 minutes.
            keep=1:numel(short.timeMin)-1;
            tc.verifyEqual(short.timeMin(end),12.1);
            tc.verifyEqual(long.timeMin(end),190);
            tc.verifyEqual(long.timeMin(keep),short.timeMin(keep));
            tc.verifyEqual(long.rateDensity(:,:,keep,:),short.rateDensity(:,:,keep,:));
            tc.verifyEqual(long.currentDoseMG(keep,:),short.currentDoseMG(keep,:));
            tc.verifyEqual(long.passiveDoseMG(keep,:),short.passiveDoseMG(keep,:));
            tc.verifyTrue(any(long.doseTimeMin==65/60));
            tc.verifyGreaterThan(min(short.deliveredMG),0);
        end
        function delayedCollectionPreservesDrugHistory(tc)
            pad=polyshape([-2 2 2 -2],[-2 -2 2 2]);
            pads=struct("role",{"ANODE","CATHODE"},"shape",{pad,translate(pad,[8 0])});
            p=struct("conductivity",.026,"stepMM",1,"drive","Total current", ...
                "current",.13,"density",0,"duration",300,"gelThicknessMM",1, ...
                "gelConcentrationWtPct",2,"gelAfterPulse","Remove","collectionMin",12);
            full=iontophoresis_design.analysis.solve(pads,p);
            p.collectionStartMin=5.125;
            p.collectionMin=6.875;
            r=iontophoresis_design.analysis.solve(pads,p);
            tc.verifyEqual(r.sweat.frames,full.sweat.frames);
            tc.verifyEqual(r.sweat.currentDoseMG,full.sweat.currentDoseMG);
            tc.verifyEqual(r.sweat.timeMin([1 end]),[5.125;12]);
            k=find(full.sweat.timeMin==5);
            rates=full.sweat.rateDensity;
            tc.verifyEqual(r.sweat.rateDensity(:,:,1,:),mean(rates(:,:,k:k+1,:),3));
            tc.verifyEqual(r.sweat.rateDensity(:,:,2:end,:),rates(:,:,k+1:end,:));
            xy=[r.x(16) r.y(15)];
            inlet=iontophoresis_design.analysis.inletSweat(r,xy,3);
            tc.verifyEqual(inlet.volume(1,:),[0 0]);
            tc.verifyGreaterThan(min(inlet.rate(1,:)),0);
            tc.verifyEqual(inlet.meanRate,inlet.volume(end,:)/6.875);
            for q=1:2
                v=iontophoresis_design.analysis.inletSweatMap(r,3,q,"Collected sweat volume");
                peak=iontophoresis_design.analysis.inletSweatMap(r,3,q,"Peak sweat rate");
                tc.verifyEqual(v(15,16),inlet.volume(end,q),RelTol=1e-6);
                tc.verifyEqual(peak(15,16),inlet.peak(q),RelTol=1e-6);
            end
            % An observation window inside a single pulse step must sample
            % the full trace without adding a transport step at either edge.
            p.collectionStartMin=1.0625;
            p.collectionMin=.125;
            short=iontophoresis_design.analysis.solve(pads,p);
            tc.verifyEqual(short.sweat.timeMin,[1.0625;1.1875]);
            tc.verifyEqual(short.sweat.doseTimeMin,full.sweat.doseTimeMin(full.sweat.doseTimeMin<=5));
            tc.verifyEqual(short.sweat.currentDoseMG,full.sweat.currentDoseMG(1:k,:));
            lo=double(rates(:,:,full.sweat.timeMin==1,:));
            hi=double(rates(:,:,full.sweat.timeMin==1.25,:));
            tc.verifyEqual(short.sweat.rateDensity,single(cat(3,(3*lo+hi)/4,(lo+3*hi)/4)));
            p.collectionStartMin=realmax;
            tc.verifyError(@()iontophoresis_design.analysis.meshPlan(pads,p),"iontophoresis:CollectionWindow");
        end
        function pulseStopsCurrentDrivenUptakeButGelKeepsReleasing(tc)
            pad=polyshape([-2 2 2 -2],[-2 -2 2 2]);
            pads=struct("role",{"ANODE","CATHODE"},"shape",{pad,translate(pad,[8 0])});
            p=struct("conductivity",.026,"stepMM",1,"drive","Total current", ...
                "current",0,"density",0,"duration",300,"gelThicknessMM",1, ...
                "gelConcentrationWtPct",2,"collectionMin",12);
            control=iontophoresis_design.analysis.solve(pads,p);
            p.current=.130;
            driven=iontophoresis_design.analysis.solve(pads,p);
            s=driven.sweat;
            pulseEnd=s.doseTimeMin==5;
            tc.verifyGreaterThan(min(s.currentDoseMG(pulseEnd,:)),0);
            tc.verifyEqual(s.currentDoseMG(end,:),s.currentDoseMG(pulseEnd,:));
            tc.verifyGreaterThan(min(s.passiveDoseMG(end,:)-s.passiveDoseMG(pulseEnd,:)),0);
            tc.verifyGreaterThan(min(s.deliveredMG),max(control.sweat.deliveredMG));
            tc.verifyLessThanOrEqual(max(s.deliveredMG),s.loadedMG);
            p.gelAfterPulse="Remove";
            removed=iontophoresis_design.analysis.solve(pads,p);
            after=removed.sweat;
            % Integrate each step's constant entry directly to the endpoint.
            % The post-pulse tail has no input, so its mass decays exactly.
            for trace={s,after}
                z=trace{1};
                times=z.doseTimeMin(:);
                mass=z.currentDoseMG+z.passiveDoseMG;
                elapsed=times(end)-times;
                kernel=diff(exp(-0.05*elapsed))./(0.05*diff(times));
                expected=kernel.'*diff(mass,1,1);
                tc.verifyEqual(z.retainedMG,expected,RelTol=1e-7);
                tc.verifyEqual(z.clearedMG,z.deliveredMG-expected,AbsTol=1e-7*max(z.deliveredMG));
            end
            tc.verifyEqual(after.currentDoseMG,s.currentDoseMG);
            tc.verifyEqual(after.passiveDoseMG(end,:),s.passiveDoseMG(pulseEnd,:));
            tc.verifyEqual(after.rateDensity(:,:,pulseEnd,:),s.rateDensity(:,:,pulseEnd,:));
            tc.verifyGreaterThan(max(after.rateDensity(:,:,end,:),[],"all"),0);
            tc.verifyLessThan(max(after.deliveredMG-s.deliveredMG),0);
            p.current=0;
            p.duration=0;
            empty=iontophoresis_design.analysis.solve(pads,p);
            tc.verifyEqual(empty.sweat.deliveredMG,[0 0]);
            p.gelAfterPulse="Unknown";
            tc.verifyError(@() iontophoresis_design.analysis.solve(pads,p),"iontophoresis:GelAfterPulse");
        end
        function glandBandUsesOnlyTheIntersectingDepth(tc)
            % A uniform face source reduces the first step to a 1-D slab.
            r=struct("step",1,"x",1:4,"y",1:3,"duration",15, ...
                "potential",zeros(3,4,4),"normal",ones(3,4));
            r.anatomy=iontophoresis_design.analysis.skinAnatomy(0:4);
            r.sliceDepth=.5:3.5;
            m=uniformMesh(3,4,4,.001,.001);
            s=iontophoresis_design.analysis.transportSweat(r,m,zeros(m.n,1),ones(3,4), ...
                uniformFaceSource(m,r),1,1,.25,@(~,~) []);
            % Solve the depth balance independently with half end volumes.
            diffusion=2.72e-8*8.314*293.15/96485;
            gradient=diff(eye(5));
            capacity=diag([.5 1 1 1 .5]);
            % Center the first step between zero and the final profile.
            matrix=capacity+(15/2)*diffusion/.001^2*(gradient'*gradient);
            dose=s.deliveredMG/182650/(12*.40*.001^3);
            surviving=integral(@(age) exp(-age*.05/60),0,15)/15;
            nodes=matrix\[surviving*dose;zeros(4,2)];
            overlap=interp1(0:4,nodes,[.8655;1.2155]);
            expected=([.269 .431]/.7)*(overlap./(.050+overlap)).*(159*[6.5 12.5]/1000);
            actual=reshape(double(s.rateDensity(:,:,end,:)),12,2);
            tc.verifyEqual(actual,repmat(expected,12,1),RelTol=2e-6);
            whole=(nodes(1:4,:)+nodes(2:5,:))/2;
            tc.verifyEqual(reshape(double(s.frames(1,1,:,end,:)),4,2),whole,AbsTol=1e-7);
        end
        function localSecretionFollowsDrugRecruitmentAtEachDepth(tc)
            r=struct("step",1,"x",1:12,"y",1:6,"duration",300, ...
                "potential",zeros(6,12,4),"normal",zeros(6,12));
            r.anatomy=iontophoresis_design.analysis.skinAnatomy(0:4);
            r.sliceDepth=.5:3.5;
            m=uniformMesh(6,12,4,.001,.001);
            % Centered synthetic overlap isolates recruitment before depth averaging.
            r.anatomy.glandDepthFraction(1:2)=.5;
            contact=zeros(6,12);
            contact(:,3:4)=1;
            r.normal(:,3:4)=150;
            s=iontophoresis_design.analysis.transportSweat(r,m,zeros(m.n,1),contact,uniformFaceSource(m,r),3,2,20,@(~,~) []);
            rateIndex=find(s.timeMin==5);
            frameIndex=find(s.frameMin==5);
            concentration=reshape(double(s.frames(:,:,1:2,frameIndex,:)),6,12,2,2);
            halfRecruitment=.050;
            coilWeights=reshape([.269 .431]/.7,1,1,2);
            active=reshape(sum(coilWeights.*concentration./(halfRecruitment+concentration),3),6,12,2);
            referenceRateDensity=reshape(159*[6.5 12.5]/1000,1,1,2);
            direct=referenceRateDensity.*active;
            actual=reshape(double(s.rateDensity(:,:,rateIndex,:)),size(direct));
            tc.verifyEqual(actual,direct,AbsTol=4e-7);
            tc.verifyGreaterThan(max(actual,[],"all"),0);
        end
        function tetrahedraIntegrateAffinePotential(tc)
            h=0.4e-3; dz=0.25e-3;
            m=uniformMesh(3,4,5,h,dz);
            [Y,X,Z]=ndgrid((0:3)*h,(0:4)*h,(0:5)*dz);
            u=2*X-3*Y+5*Z;
            volume=3*4*5*h^2*dz;
            tc.verifyEqual(sum(m.mass),volume,RelTol=1e-12);
            tc.verifyEqual(sum(m.g.*(u(m.left)-u(m.right)).^2), ...
                (2^2+3^2+5^2)*volume,RelTol=1e-12);
            tc.verifyEqual(sum(m.weights),1,AbsTol=1e-14);
        end
        function symmetricPadsPreserveMirrorSymmetryThroughCollection(tc)
            left=polyshape([-7 -3 -3 -7],[-5 -5 5 5]);
            pads=struct("role",{"ANODE","CATHODE"},"shape",{left,translate(left,[10 0])});
            p=struct("conductivity",.026,"stepMM",1,"drive","Total current", ...
                "current",.13,"density",0,"duration",300,"gelThicknessMM",1, ...
                "gelConcentrationWtPct",1,"collectionMin",10);
            r=iontophoresis_design.analysis.solve(pads,p);
            volume=iontophoresis_design.analysis.inletSweatMap(r,1,2,"Collected sweat volume");
            % Allow iterative solve error and single-precision field storage.
            for item={r.potential,r.field,r.normal,r.sweat.frames,r.sweat.rateDensity,volume}
                value=double(item{1});
                peak=max(abs(value),[],"all");
                tc.verifyGreaterThan(peak,0);
                tc.verifyLessThan(max(abs(value-flip(value,1)),[],"all"),1e-6*peak);
            end
        end
        function positiveCarbacholDriftsTowardLowerPotential(tc)
            r=struct("step",1,"x",1:8,"y",1:3,"duration",60, ...
                "potential",zeros(3,8,4),"normal",zeros(3,8));
            r.normal(2,4)=10;
            r.anatomy=iontophoresis_design.analysis.skinAnatomy(0:4);
            r.sliceDepth=.5:3.5;
            m=uniformMesh(3,8,4,.001,.001);
            [~,x,~]=ndgrid(0:3,0:8,0:4);
            right=iontophoresis_design.analysis.transportSweat(r,m,-.02*x(:),ones(3,8),uniformFaceSource(m,r),1,2,1,@(~,~) []);
            left=iontophoresis_design.analysis.transportSweat(r,m,.02*x(:),ones(3,8),uniformFaceSource(m,r),1,2,1,@(~,~) []);
            stationary=iontophoresis_design.analysis.transportSweat(r,m,zeros(m.n,1),ones(3,8),uniformFaceSource(m,r),1,2,1,@(~,~) []);
            rightDose=double(sum(right.frames(:,:,:,end,1),[1 3]));
            leftDose=double(sum(left.frames(:,:,:,end,1),[1 3]));
            diffusionDose=double(sum(stationary.frames(:,:,:,end,1),[1 3]));
            diffusionCentre=sum(r.x.*diffusionDose)/sum(diffusionDose);
            tc.verifyGreaterThan(sum(r.x.*rightDose)/sum(rightDose),diffusionCentre);
            tc.verifyLessThan(sum(r.x.*leftDose)/sum(leftDose),diffusionCentre);
            tc.verifyEqual(right.currentDoseMG,left.currentDoseMG,AbsTol=1e-12);
        end
        function anodeSourceUsesTheSolvedContactCurrent(tc)
            h=.001;
            x=(.5:7.5);
            y=(.5:4.5);
            m=uniformMesh(numel(y),numel(x),4,h,h);
            anode=polyshape([.75 2.25 2.25 .75],[.75 .75 3.25 3.25]);
            cathode=translate(anode,[4 0]);
            pads=struct("role",{"ANODE","CATHODE"},"shape",{anode,cathode});
            coverage=zeros(numel(y),numel(x));
            coverage(1:4,1:3)=[.0625 .25 .0625; .25 1 .25; .25 1 .25; .0625 .25 .0625];
            coverage(:,5:7)=coverage(:,1:3);
            contactId=double(coverage>0);
            contactId(:,5:7)=2*contactId(:,5:7);
            parts=iontophoresis_design.analysis.contactOverlap(anode,x,y,1)+ ...
                iontophoresis_design.analysis.contactOverlap(cathode,x,y,1);
            tc.verifyEqual(reshape(full(sum(parts,1))/4,size(coverage)),coverage,AbsTol=1e-12);
            [r,~,source]=iontophoresis_design.analysis.tetraConduction( ...
                m,pads,.026,h,h,.13,.1,parts,contactId,true);
            tc.verifyTrue(r.limited);
            tc.verifyEqual(full(sum(source,"all"))*1000,r.padMA(1),RelTol=1e-12);
            tc.verifyEqual(reshape(full(sum(source,1)),size(coverage)),max(0,r.normal)*h^2,AbsTol=1e-15);
            % Only these vertex patches have positive overlap with the anode.
            [i,j]=find(source);
            tc.verifyTrue(all(parts(sub2ind(size(parts),i,j))>0));
            allowed=false(numel(y)+1,numel(x)+1);
            allowed(2:4,2:3)=true;
            tc.verifyEqual(nnz(source(~allowed(:),:)),0);
            tc.verifyGreaterThan(nnz(sum(source(allowed(:),:),2)),0);
        end
        function rotatedPerforationsUseActualArea(tc)
            angles=(0:5)*pi/3;
            pad=polyshape([-3 3 3 -3],[-2 -2 2 2]);
            hole=polyshape(.41*cos(angles),.41*sin(angles));
            for x=-2:2
                pad=subtract(pad,translate(hole,[x 0]));
            end
            pad=rotate(pad,19);
            axisMM=-4:.5:4;
            parts=iontophoresis_design.analysis.contactOverlap(pad,axisMM,axisMM,.5);
            tc.verifyEqual(full(sum(parts,"all"))*.25^2,area(pad),AbsTol=1e-10);
            % Center cell lies completely inside the central hexagon.
            tc.verifyEqual(nnz(parts(:,sub2ind([17 17],9,9))),0);
        end
        function nearVertexMotionPreservesContactFlux(tc)
            pad=polyshape([-.25 4 4 -.25],[0 0 4 4]);
            p=struct("conductivity",.026,"stepMM",.5,"duration",300, ...
                "drive","Total current","current",.13,"density",.43);
            flux=cell(1,2);
            for k=1:2
                shift=(2*k-3)*1e-5;
                pads=struct("role",{"ANODE","CATHODE"},"shape",{pad,translate(pad,[8.25+shift 0])});
                r=iontophoresis_design.analysis.solve(pads,p);
                flux{k}=max(0,r.normal);
            end
            % A 20 nm shift is 4e-5 of a cell. Allow 0.1% redistribution.
            tc.verifyLessThan(sum(abs(flux{1}-flux{2}),"all")/sum(flux{1},"all"),1e-3);
        end
        function movingLayoutPreservesFieldsAndCollection(tc)
            plate=polyshape([0 6 6 0],[0 0 6 6]);
            hole=polyshape([2 4 4 2],[2 2 4 4]);
            pads=struct("role",{"ANODE","CATHODE"},"shape",{subtract(plate,hole),translate(plate,[10 0])});
            p=struct("conductivity",.026,"stepMM",.5,"drive","Total current", ...
                "current",.13,"density",0,"duration",300,"gelThicknessMM",1, ...
                "gelConcentrationWtPct",1,"collectionMin",40);
            r=iontophoresis_design.analysis.solve(pads,p);
            delta=[1604.12345 1792.12345];
            for k=1:numel(pads)
                pads(k).shape=translate(pads(k).shape,delta);
            end
            plan=iontophoresis_design.analysis.meshPlan(pads,p);
            moved=iontophoresis_design.analysis.solve(pads,p);
            tc.verifyEqual([numel(moved.x) numel(moved.y)],plan.dims);
            tc.verifyEqual([moved.x(1) moved.y(1)],plan.origin+p.stepMM/2,AbsTol=1e-12);
            tc.verifyEqual(moved.x,r.x+delta(1),AbsTol=1e-12);
            tc.verifyEqual(moved.y,r.y+delta(2),AbsTol=1e-12);
            tc.verifyEqual(moved.contactAreaMM2,[32;36],AbsTol=1e-10);
            tc.verifyEqual(moved.voltage,r.voltage,RelTol=1e-10);
            tc.verifyEqual(moved.normal,r.normal,AbsTol=1e-10);
            tc.verifyEqual(moved.sweat.rateDensity,r.sweat.rateDensity);
            inlet=iontophoresis_design.analysis.inletSweat(r,[3 3],2);
            shifted=iontophoresis_design.analysis.inletSweat(moved,[3 3]+delta,2);
            tc.verifyGreaterThan(max(inlet.volume(end,:)),0);
            tc.verifyEqual(shifted.volume,inlet.volume,AbsTol=1e-10);
        end
        function subcellHolePreservesContactArea(tc)
            solid=polyshape([0 4 4 0],[0 0 4 4]);
            cut=polyshape([1.11 1.19 1.19 1.11],[1.31 1.31 1.39 1.39]);
            pads=struct("role",{"ANODE","CATHODE"},"shape",{subtract(solid,cut),translate(solid,[8 0])});
            p=struct("study","Pilocarpine · Kim","conductivity",0.026,"stepMM",0.5, ...
                "drive","Total current","current",0.25,"density",0.2,"duration",300);
            r=iontophoresis_design.analysis.solve(pads,p);
            tc.verifyEqual(r.subgridHoles,1);
            tc.verifyEqual(r.contactAreaMM2,[16-0.08^2;16],AbsTol=1e-10);
            tc.verifyEqual(r.padMA,[0.25;-0.25],AbsTol=1e-7);
        end
        function mirroredPadsShareCurrent(tc)
            pads = iontophoresis_design.sourceFiles.readLayout(fullfile(fileparts(which("labkit_IontophoresisDesign_app")),"+iontophoresis_design","+sourceFiles","examples","parallel-pads.dxf"));
            [pads([1 2]).role] = deal("ANODE");
            pads(3).role = "CATHODE";
            p = struct("mesh","64","drive","Total current","current",0.25,"density",0.2,"duration",300);
            r = iontophoresis_design.analysis.solve(pads,p);
            tc.verifyEqual(r.padMA,[0.125;0.125;-0.25],AbsTol=1e-7);
            h = r.step*1e-3;
            tc.verifyEqual(sum(r.charge,"all")*h^2,0.075,AbsTol=1e-8);
            k = 2*pi/(numel(r.x)*h);
            mode = cos(k*((1:numel(r.x))-0.5)*h);
            fluxMode = mean(r.normal.*mode,"all");
            actual = squeeze(mean(r.potential.*mode,[1 2]));
            % Continuous layered Fourier mode from the insulating bottom.
            % Interface state is [potential; downward current density].
            dz = diff(r.zEdges)*1e-3;
            state = [1;0];
            expected = zeros(size(actual));
            for j=numel(dz):-1:1
                half = k*dz(j)/2;
                admittance = k*r.sigma(j);
                transfer = [cosh(half) sinh(half)/admittance; ...
                    admittance*sinh(half) cosh(half)];
                mid = transfer*state;
                expected(j) = mid(1);
                state = transfer*mid;
            end
            tc.verifyGreaterThan(abs(fluxMode),0.01);
            tc.verifyEqual(actual,expected*(fluxMode/state(2)),RelTol=0.025);
            limited=p;
            limited.maxVoltage=compose("%.17g",r.voltage/2);
            clipped=iontophoresis_design.analysis.solve(pads,limited);
            tc.verifyTrue(clipped.limited);
            tc.verifyEqual(clipped.padMA,r.padMA/2,AbsTol=1e-8);
            tc.verifyEqual(clipped.field,r.field/2,RelTol=1e-10);
            tc.verifyEqual(clipped.charge,r.charge/2,AbsTol=1e-7);
            tc.verifyEqual(clipped.requiredVoltage,r.voltage,RelTol=1e-10);
            limited.maxVoltage="0";
            clipped=iontophoresis_design.analysis.solve(pads,limited);
            tc.verifyEqual(clipped.totalMA,0);
            tc.verifyEqual(clipped.resistanceOhm,r.resistanceOhm);
            p.drive = "Mean anode density";
            p.density = r.meanDensity;
            matched = iontophoresis_design.analysis.solve(pads,p);
            tc.verifyEqual(matched.field,r.field,AbsTol=1e-8);
            p.duration = 600;
            longer = iontophoresis_design.analysis.solve(pads,p);
            tc.verifyEqual(longer.charge,2*r.charge,AbsTol=1e-8);
            p.drive="Total current";
            p.current=250;
            p.duration=30000;
            extreme=iontophoresis_design.analysis.solve(pads,p);
            tc.verifyEqual(extreme.field,1000*r.field,RelTol=1e-8);
            tc.verifyEqual(extreme.charge,1e5*r.charge,AbsTol=1e-6);
            tc.verifyEqual(extreme.resistanceOhm,r.resistanceOhm);
            p.duration=0;
            p.drive="Mean anode density";
            p.density=10;
            zeroTime=iontophoresis_design.analysis.solve(pads,p);
            tc.verifyEqual(zeroTime.meanDensity,10,RelTol=1e-12);
            tc.verifyEqual(max(zeroTime.charge,[],"all"),0);
            p.density=0;
            zero=iontophoresis_design.analysis.solve(pads,p);
            exposure=iontophoresis_design.analysis.mapData(zero,"Anodal exposure",1);
            tc.verifyEqual(max(abs([zero.field(:);zero.padMA;exposure(:)])),0);
            tc.verifyEqual(zero.resistanceOhm,r.resistanceOhm);
            p.current=-1;
            tc.verifyError(@()iontophoresis_design.analysis.solve(pads,p),"iontophoresis:Parameters");
        end
        function selectsThreeDimensionalTissueTargets(tc)
            src=fullfile(fileparts(which("labkit_IontophoresisDesign_app")), ...
                "+iontophoresis_design","+sourceFiles","examples","asymmetric-pads.dxf");
            pads=iontophoresis_design.sourceFiles.readLayout(src);
            [pads(1:2).role]=deal("ANODE");
            pads(3).role="CATHODE";
            p=struct("mesh","32","drive","Total current","current",0.25,"density",0.2,"duration",300);
            targets=iontophoresis_design.analysis.skinTargets();
            depths=[2.514 2.514 5.514 13.514];
            for j=1:numel(targets)
                p.target=targets(j).title;
                r=iontophoresis_design.analysis.solve(pads,p);
                tc.verifyEqual(r.zEdges(end),depths(j),AbsTol=1e-11);
                tc.verifyEqual(size(r.field,3),numel(r.sliceDepth));
                tc.verifyEqual(sum(r.padMA),0,AbsTol=2e-8);
                if targets(j).uniform
                    tc.verifyEqual(r.resistanceOhm,r.reference.resistanceOhm);
                    tc.verifyEqual(r.sigma,0.1*ones(size(r.sigma)));
                else
                    tc.verifyEqual(unique(r.layers,"stable"),targets(j).layers);
                    tc.verifyEqual(r.resistanceOhm,r.stratified.resistanceOhm);
                end
            end
        end
        function mirroredPatternWithInsulatingVoids(tc)
            file = fullfile(fileparts(which("labkit_IontophoresisDesign_app")), ...
                "+iontophoresis_design","+sourceFiles","examples","patterned-array.dxf");
            pads = iontophoresis_design.sourceFiles.readLayout(file);
            [pads([1 3]).role] = deal("ANODE");
            [pads([2 4]).role] = deal("CATHODE");
            p = struct("mesh","64","drive","Total current","current",0.25,"density",0.2,"duration",300);
            r = iontophoresis_design.analysis.solve(pads,p);
            tc.verifyEqual(r.geometry.area,[38;40;38;40],AbsTol=1e-9);
            tc.verifyEqual(r.geometry.gap,4*ones(4,1),AbsTol=1e-9);
            tc.verifyEqual(r.padMA,[1;-1;1;-1]*0.125,AbsTol=1e-7);
            % Each centre lies well inside a rectangular cutout or open slot.
            for y=[-5 5]
                [~,iy] = min(abs(r.y-y));
                for x=[-4 6]
                    [~,ix] = min(abs(r.x-x));
                    tc.verifyEqual(r.normal(iy,ix),0);
                end
            end
            p.mesh = "96";
            fine = iontophoresis_design.analysis.solve(pads,p);
            tc.verifyEqual(fine.reference.resistanceOhm,r.reference.resistanceOhm,RelTol=0.05);
            tc.verifyEqual(fine.padMA,r.padMA,AbsTol=1e-7);
            tc.verifyGreaterThan(fine.resistanceOhm,fine.reference.resistanceOhm);
        end
        function asymmetricParallelAndPower(tc)
            file = fullfile(fileparts(which("labkit_IontophoresisDesign_app")), ...
                "+iontophoresis_design","+sourceFiles","examples","asymmetric-pads.dxf");
            pads = iontophoresis_design.sourceFiles.readLayout(file);
            [pads([1 2]).role] = deal("ANODE");
            pads(3).role = "CATHODE";
            p = struct("mesh","64","drive","Total current","current",0.25,"density",0.2,"duration",300);
            r = iontophoresis_design.analysis.solve(pads,p);
            tc.verifyEqual(r.geometry.gap,[2;7;2],AbsTol=1e-10);
            tc.verifyEqual(r.geometry.width,[6;4;4],AbsTol=1e-10);
            tc.verifyGreaterThan(r.padMA(1),r.padMA(2));
            tc.verifyGreaterThan(r.padMA(2),0);
            tc.verifyEqual(r.padMA(3),-0.25,AbsTol=1e-8);
            tc.verifyEqual(sum(r.padMA(1:2)),0.25,AbsTol=1e-8);
            % Joule dissipation from independent face differences, including
            % the surface half cells, must equal the terminal power I^2 R.
            u = r.potential;
            h = r.step*1e-3;
            dz = diff(r.zEdges)*1e-3;
            lateral = squeeze(sum(diff(u,1,1).^2,[1 2])+sum(diff(u,1,2).^2,[1 2]));
            half = dz./(2*r.sigma);
            vertical = squeeze(sum(diff(u,1,3).^2,[1 2]));
            power = (dz.*r.sigma)*lateral+(h^2./(half(1:end-1)+half(2:end)))*vertical;
            tc.verifyGreaterThan(r.resistanceOhm,r.reference.resistanceOhm);
            tc.verifyEqual(sum(r.reference.padMA),0,AbsTol=1e-8);
            terminal = r.voltage*(r.normal>0);
            power = power+sum(r.normal.*(terminal-u(:,:,1)),"all")*h^2;
            tc.verifyEqual(r.resistanceOhm,power/(0.25e-3)^2,RelTol=1e-6);
            % Reversing both terminals in a linear conductor preserves R.
            roles = string({pads.role});
            for i=1:numel(pads)
                if roles(i)=="ANODE"
                    pads(i).role="CATHODE";
                else
                    pads(i).role="ANODE";
                end
            end
            reverse = iontophoresis_design.analysis.solve(pads,p);
            tc.verifyEqual(reverse.padMA,-r.padMA,AbsTol=1e-7);
            tc.verifyEqual(reverse.resistanceOhm,r.resistanceOhm,RelTol=1e-6);
        end
    end
end

function m=uniformMesh(ny,nx,nz,h,dz)
m=iontophoresis_design.analysis.tetraMesh(ny,nx,nz,h,dz);
faces=(1:ny*nx)';
nodes=m.base(faces)+m.offset(1:4)';
m.areaShare=sparse(nodes(:),repmat(faces,4,1),.25,(ny+1)*(nx+1),ny*nx);
end

function source=uniformFaceSource(m,r)
% A prescribed face current split uniformly among the four top vertices.
faces=find(r.normal>0);
nodes=m.base(faces)+m.offset(1:4)';
faceA=r.normal(faces)*(r.step/1000)^2;
source=sparse(nodes(:),repmat(faces,4,1),repmat(faceA/4,4,1), ...
    prod(m.size(1:2)+1),prod(m.size(1:2)));
end
