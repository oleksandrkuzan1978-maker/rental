# Start the existing three-service deployment in Docker Desktop on Windows.
param([switch]$ConfigOnly)
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
Push-Location $projectRoot
try {
    Get-Command docker -ErrorAction Stop | Out-Null
    $serverOS = & docker info --format '{{.OSType}}'
    if ($LASTEXITCODE -ne 0 -or $serverOS -ne 'linux') {
        throw 'Docker Desktop must be running with Linux containers and accessible from this terminal.'
    }

    if (-not (Test-Path -LiteralPath '.env')) {
        throw 'The .env file is missing from the project root.'
    }

    $script:composeArguments = @('compose', '--project-directory', $projectRoot,
        '--env-file', '.env', '-f', 'deploy/docker/docker-compose.yml')
    function Invoke-Compose {
        & docker @script:composeArguments @args
        if ($LASTEXITCODE -ne 0) { throw "Docker Compose failed (exit code $LASTEXITCODE)." }
    }

    Invoke-Compose config --quiet
    if ($ConfigOnly) {
        Invoke-Compose build web
        Invoke-Compose up -d --no-deps web
        Invoke-Compose ps
        return
    }
    Invoke-Compose build --pull
    Invoke-Compose down --remove-orphans
    Invoke-Compose up -d --wait db
    $prepareCommand = 'mkdir -p /rental/media /rental/staticfiles && chown -R rental:rental /rental/media /rental/staticfiles && gosu rental python manage.py migrate --noinput && gosu rental python manage.py createcachetable && gosu rental python manage.py collectstatic --noinput'
    Invoke-Compose run --rm --no-deps --user 0:0 web sh -ec $prepareCommand
    Invoke-Compose up -d --wait
    Invoke-Compose ps
    Write-Host 'Containers are ready. With the default settings, open http://localhost:8080/'
    Write-Host 'The existing native MySQL database was not changed. The Docker database is separate.'
}
finally {
    Pop-Location
}
