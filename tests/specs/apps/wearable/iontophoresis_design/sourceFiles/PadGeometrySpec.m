classdef PadGeometrySpec < matlab.unittest.TestCase
    methods (Test,TestTags={'Contract:source','Env:headless'})
        function recoversMillimetreAreasAndRoles(tc)
            path = fullfile(fileparts(which("labkit_IontophoresisDesign_app")),"+iontophoresis_design","+sourceFiles","examples","parallel-pads.dxf");
            stop=@() error("iontophoresis_design:ImportCancelled","Import cancelled.");
            tc.verifyError(@() iontophoresis_design.sourceFiles.readLayout(path,stop), ...
                "iontophoresis_design:ImportCancelled");
            pads = iontophoresis_design.sourceFiles.readLayout(path);
            tc.verifyEqual(string({pads.role}),repmat("Unassigned",1,3));
            % A 256-sided inscribed circle has <0.02% area deficit.
            tc.verifyEqual(area(pads(1).shape),9*pi,RelTol=2e-4);
            tc.verifyEqual(area(pads(3).shape),24);
            raw = strip(readlines(path));
            raw(find(raw=="$INSUNITS")+2)="1";
            folder = tc.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            inch = fullfile(folder,"scaled.dxf");
            writelines(raw,inch);
            scaled=iontophoresis_design.sourceFiles.readLayout(inch);
            tc.verifyEqual(area(scaled(1).shape),area(pads(1).shape)*25.4^2,RelTol=1e-10);
        end
        function mixedCadEntities(tc)
            path=fullfile(fileparts(which("labkit_IontophoresisDesign_app")), ...
                "+iontophoresis_design","+sourceFiles","examples","mixed-contours.dxf");
            [pads,summary]=iontophoresis_design.sourceFiles.readLayout(path);
            tc.verifyFalse(contains(summary,"Skipped"));
            % Cubic Bezier arch, 2D polyline, bulged polyline, circle,
            % translated ACIS REGION, semicircle plus line, ellipse.
            tc.verifyEqual(arrayfun(@(p) area(p.shape),pads), ...
                [7.2 4 4+pi/2 pi 4 pi/2 1.125*pi],RelTol=5e-4);
            [x,y]=centroid(pads(5).shape);
            tc.verifyEqual([x y],[8 1],AbsTol=1e-10);
        end
        function crossedLinesEncloseAFace(tc)
            folder=tc.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            path=fullfile(folder,"crossings.dxf");
            seg=[-1 0 5 0;-1 2 5 2;0 -1 0 3;4 -1 4 3];
            records=cell(4,1);
            for k=1:4
                records{k}=["0";"LINE";"8";"0";"10";seg(k,1);"20";seg(k,2); ...
                    "11";seg(k,3);"21";seg(k,4)];
            end
            writelines(["0";"SECTION";"2";"ENTITIES";vertcat(records{:});"0";"ENDSEC";"0";"EOF"],path);
            pad=iontophoresis_design.sourceFiles.readLayout(path);
            tc.verifyEqual(area(pad.shape),8,AbsTol=1e-12);
        end
        function resolvesJoinedEdgesAndNestedIslands(tc)
            folder=tc.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            file=fullfile(folder,"outline.dxf");
            records=cell(6,1);
            xy=[0 0;10 0;10 10;0 10;0 0];
            for k=[3 1 4 2]
                records{k}=["0";"LINE";"8";"arbitrary";"10";xy(k,1);"20";xy(k,2); ...
                    "11";xy(k+1,1);"21";xy(k+1,2)];
            end
            radii=[3 1];
            for j=1:2
                radius=radii(j);
                records{4+j}=["0";"CIRCLE";"8";"0";"10";"5";"20";"5";"40";radius];
            end
            writelines(["0";"SECTION";"2";"ENTITIES";vertcat(records{:});"0";"ENDSEC";"0";"EOF"],file);
            [pads,~,catalog]=iontophoresis_design.sourceFiles.readLayout(file);
            tc.verifyEqual(sort(unique(string({catalog.layer}))),["0","arbitrary"]);
            tc.verifyEqual(sort([catalog.level]),[1 1 2]);
            tc.verifyEqual(sort(arrayfun(@(p) area(p.shape),pads)), ...
                [pi 100-9*pi],RelTol=2e-4);
        end
    end
end
