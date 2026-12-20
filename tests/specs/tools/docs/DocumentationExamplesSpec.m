classdef DocumentationExamplesSpec < matlab.unittest.TestCase
    % Documentation validation covers examples and accepted Change history.

    methods (Test, TestTags = {'Contract:system', 'Env:headless'})
        function markedRuntimeFailureRejectsDocumentation(testCase)
            source = testCase.documentationCopy();
            testCase.appendExample(source, [ ...
                "<!-- labkit-runnable-example -->", "```matlab", ...
                "exampleLocalValue = 7;", "```", "", ...
                "<!-- labkit-runnable-example -->", "```matlab", ...
                "assert(~exist('exampleLocalValue', 'var'));", ...
                "error('example:ExpectedFailure', 'Synthetic example failed.');", "```"]);
            try
                checkLabKitDocs(source);
                testCase.assertFail("Broken example was accepted.");
            catch exception
                testCase.verifyEqual(string(exception.identifier), "LabKit:Docs:ExampleFailed");
                testCase.assertNumElements(exception.cause, 1);
                testCase.verifyEqual(string(exception.cause{1}.identifier), "example:ExpectedFailure");
            end
        end

        function rejectsDisconnectedChangeHistory(testCase)
            source = testCase.documentationCopy();
            record = fullfile(source,"changes","2026","CHG-20260101-disconnected.md");
            lines = ["# Missing predecessor"; ""; "```labkit-change"; ...
                "id: CHG-20260101-disconnected"; "date: 2026-01-01"; ...
                "type: fix"; "compatibility: compatible"; ...
                "component: labkit.sample | 1.0.0 -> 1.0.1"; "```"; ""; ...
                "## Why"; ""; "Missing input."; ""; "## What changed"; ""; ...
                "Check the input."; ""; "## Impact"; ""; "Earlier feedback."; ...
                ""; "## Compatibility and limits"; ""; "No migration."];
            writelines(lines, record);
            testCase.verifyError(@() checkLabKitDocs(source), ...
                "LabKit:Docs:InvalidVersionHistory");
        end

        function markerWithoutMatlabFenceIsRejected(testCase)
            source = testCase.documentationCopy();
            testCase.appendExample(source, [ ...
                "<!-- labkit-runnable-example -->", "```text", "not MATLAB", "```"]);
            testCase.verifyError(@() checkLabKitDocs(source), ...
                "LabKit:Docs:InvalidRunnableExample");
        end
    end

    methods (Access = private)
        function source = documentationCopy(testCase)
            repository = fileparts(fileparts(fileparts(fileparts(fileparts( ...
                mfilename("fullpath"))))));
            testCase.applyFixture(matlab.unittest.fixtures.PathFixture( ...
                fullfile(repository, "tools", "docs")));
            folder = testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture);
            source = fullfile(folder.Folder, "docs");
            copyfile(fullfile(repository, "docs"), source);
        end

        function appendExample(~, source, lines)
            fid = fopen(fullfile(source, "README.md"), "a");
            cleanup = onCleanup(@() fclose(fid));
            fprintf(fid, "\n%s\n", strjoin(lines, newline));
            clear cleanup
        end
    end
end
