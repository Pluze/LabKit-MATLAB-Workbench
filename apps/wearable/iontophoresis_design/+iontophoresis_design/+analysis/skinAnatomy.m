function anatomy=skinAnatomy(edges)
% Reference volar forearm landmarks (mm), not electrical layer boundaries.
% Volar SC and dermis: DOI 10.2478/joeb-2019-0003. Total epidermis:
% DOI 10.1111/jdv.18123. Histology locates secretory coils near the
% dermal-fat junction (DOI 10.1111/srt.12985). The band uses the upper
% reported coil size (0.7 mm, DOI 10.1063/1.4921039) as its thickness.
boundary=[0.012 0.081 1.081];
coilDiameterMM=0.7;
glandBand=boundary(3)+coilDiameterMM*[-0.5 0.5];
top=edges(1:end-1);
base=edges(2:end);
bound=[0 boundary Inf];
names=["Stratum corneum","Viable epidermis","Dermis","Subcutaneous / deeper tissue"];
region=strings(size(top));
overlapTop=max(top,glandBand(1));
glandWeight=max(0,min(base,glandBand(2))-overlapTop);
% Position of the occupied interval midpoint between the two mesh planes.
glandDepthFraction=zeros(size(top));
inside=glandWeight>0;
glandDepthFraction(inside)=(overlapTop(inside)-top(inside)+glandWeight(inside)/2)./(base(inside)-top(inside));
for k=1:numel(top)
    overlaps=base(k)>bound(1:end-1) & top(k)<bound(2:end);
    region(k)=join(names(overlaps)," / ");
end
labels=compose("%.4g–%.4g mm · %s",top(:),base(:),region(:)).';
labels(glandWeight>0)=labels(glandWeight>0)+" · Eccrine band";
anatomy=struct("labels",labels,"region",region,"glandWeight",glandWeight, ...
    "glandDepthFraction",glandDepthFraction,"boundary",boundary,"glandBand",glandBand);
end
