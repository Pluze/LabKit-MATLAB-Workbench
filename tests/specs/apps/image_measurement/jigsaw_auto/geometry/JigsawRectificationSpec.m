classdef JigsawRectificationSpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:source', 'Env:headless'})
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
