# Batched GitHub publication plan

The repository starts on local main with no commits or configured remote. The implementation and documentation are present in the working tree. These are publication batches for review. Build and automated checks apply to the assembled fourth batch.

In PowerShell, enter the repository and check your identity. Review output locally before continuing.

    Set-Location C:\GitHub\ContextCompiler
    git status --short --branch
    git diff --cached --name-only
    git remote -v
    git var GIT_AUTHOR_IDENT

Define these review helpers once in the current PowerShell session.

    function Review-ContextCompilerBatch {
        git diff --cached --check
        if ($LASTEXITCODE -ne 0) { throw 'Fix the staged diff before proceeding.' }
        git diff --cached --name-status
        git --no-pager diff --cached
        git grep --cached -Il -E 'BEGIN ([A-Z]+ )?PRIVATE KEY|ghp_[[:alnum:]]{30,}|github_pat_[[:alnum:]_]{30,}|AKIA[0-9A-Z]{16}|sk-(proj-)?[[:alnum:]_-]{24,}'
        if ($LASTEXITCODE -eq 0) { throw 'Review the staged paths flagged by the secret scan.' }
        if ($LASTEXITCODE -gt 1) { throw 'The staged secret scan could not run.' }
    }

Run each staging and review block separately. Run its commit command after confirming the displayed diff and secret scan. Review any generated paths, personal identifiers, source excerpts and benchmark fixtures before publication.

## Batch 1

    git add -- .gitignore .gitattributes pyproject.toml LICENSE schemas src/contextcompiler/__init__.py src/contextcompiler/ir.py
    Review-ContextCompilerBatch

    git commit -m "Initialize packaging, schemas, and Context IR"

## Batch 2

    git add -- src/contextcompiler/sources.py src/contextcompiler/parse.py src/contextcompiler/analysis.py src/contextcompiler/tokens.py src/contextcompiler/token_cache.py
    Review-ContextCompilerBatch

    git commit -m "Add source parsing and dependency analysis"

## Batch 3

    git add -- src/contextcompiler/select.py src/contextcompiler/bundle.py src/contextcompiler/pipeline.py src/contextcompiler/integrations.py src/contextcompiler/demo.py src/contextcompiler/cli.py src/contextcompiler/__main__.py
    Review-ContextCompilerBatch

    git commit -m "Add selection, bundles, and command line interface"

## Batch 4

    git add -- README.md AGENTS.md CHANGELOG.md CONTRIBUTING.md SECURITY.md HANDOFF.md docs examples benchmarks tests skills .github/workflows
    Review-ContextCompilerBatch

    git commit -m "Add evaluation, documentation, tests, and CI"

After the fourth commit, install, verify, and check the clean state.

    python -m pip install -e ".[dev]"
    python -m unittest discover -s tests -v
    contextcompiler demo --output out/publication-demo
    contextcompiler verify out/publication-demo
    python benchmarks/run.py
    git status --short --branch
    git log --oneline -4

If the GitHub repository does not exist, create an empty Reality361/ContextCompiler repository in the GitHub UI. Choose visibility and leave initialization unchecked. If the repository already exists, inspect its branches before selecting the push target. Configure origin if it is missing.

    git remote add origin https://github.com/Reality361/ContextCompiler.git
    git remote -v
    git ls-remote --heads origin

If a different origin already exists, inspect it before choosing whether to change it.

    git remote get-url origin
    git remote set-url origin https://github.com/Reality361/ContextCompiler.git

For an empty repository, push local main. If main already exists, inspect it before publishing. Use a separate branch and a pull request if the remote history should be retained.

    git push -u origin main

For publication from a separate branch after checking the remote history:

    git fetch origin
    git log --oneline --left-right origin/main...main
    git push origin main:refs/heads/contextcompiler/initial-import

If GitHub reports unrelated histories, review the two repositories and choose the intended import workflow before attempting to merge. After publication, check the GitHub Actions matrix and inspect the rendered README. Prepare a release after reviewing the CI results and local release contents.
