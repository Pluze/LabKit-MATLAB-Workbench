classdef JigsawRectificationSpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:source', 'Env:headless'})
        function requiresPerspectiveAcrossMultipleInliers(testCase)
            % Symmetric sample positions give a unit intercept. Cubing
            % affine inverse depth supplies exact pinhole area measurements.
            [x,y] = meshgrid([-.4 0 .4],[-.4 -.2 .2 .4]);
            xy = [x(:) y(:)];
            areas = 900*(1 + .4*xy(:,2)).^3;
            [local,gradient] = jigsaw_auto.geometry.areaPlane(xy,areas);
            % Allow double rounding in the least-squares fit and cube.
            testCase.verifyEqual(local,areas,RelTol=1e-12);
            testCase.verifyEqual(gradient,[0;.4],AbsTol=1e-12);

            % A single distant sample gives the same apparent range
            % without corroboration at the far end of the frame.
            xy(:,2) = xy(:,2)/4;
            xy(end,2) = .45;
            areas = 900*(1 + .4*xy(:,2)).^3;
            [local,gradient] = jigsaw_auto.geometry.areaPlane(xy,areas);
            testCase.verifyEmpty(local);
            testCase.verifyEmpty(gradient);
        end

        function verifiesRectification(testCase)
            [x,y]=meshgrid(0:180,0:180);
            rgb=cat(3,x/180,y/180,zeros(size(x)));
            mask=x>=40 & x<=140 & y>=40 & y<=140;
            [a,m]=jigsaw_auto.geometry.PieceGeometry.rectify(rgb,mask,[40 40;140 40;140 140;40 140]);
            testCase.verifyEqual(m,mask);
            testCase.verifyEqual(a(91,91,1),.5,AbsTol=1e-12);
            testCase.verifyEqual(a(1,1,1),1);
        end
    end
end
