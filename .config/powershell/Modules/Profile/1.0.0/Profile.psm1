# Profile PowerShell Module
# Contains custom functions and aliases for personal use

function Open-GitRemoteUrl {
    [CmdletBinding()]
    param (
        [Parameter(Mandatory=$false)]
        [string]
        $RemoteName = 'origin'
    )

    begin {}

    process {
        Start-Process -FilePath (git remote get-url $RemoteName)
    }

    end {}
}

function Sync-GitRemote {
    [CmdletBinding()]
    [Diagnostics.CodeAnalysis.SuppressMessageAttribute(
        'PSPossibleIncorrectUsageOfRedirectionOperator', '',
        Justification = '2>$null on native git intentionally silences stderr'
    )]
    param (
        [Parameter(Mandatory = $false)]
        [ValidateNotNullOrEmpty()]
        [Alias('b')]
        [string]
        $Branch,

        [Parameter(Mandatory = $false)]
        [Alias('f')]
        [switch]
        $Force
    )

    begin {}

    process {
        $b = git branch --show-current
        $trunk = $null
        if ($b -notmatch '(main|master)') {
            if (git branch | Select-String -Pattern main) {
                $trunk = 'main'
                git checkout $trunk
            } else {
                $trunk = 'master'
                git checkout $trunk
            }

            if ($Force.IsPresent) {
                git branch -D $b
            }
        }

        if ($null -eq $trunk) {
            if ($null -eq (git branch | Select-String -Pattern 'main')) {
                $trunk = 'master'
            } else {
                $trunk = 'main'
            }
        }

        $pullRemote = if (git remote get-url upstream 2>$null) { 'upstream' } else { 'origin' }
        git pull $pullRemote $trunk
        if ($pullRemote -eq 'upstream') {
            git push
        }
        git remote prune origin
        if (-not [string]::IsNullOrEmpty($Branch)) {
            git branch -D $branch
        }
    }

    end {}
}

function Get-TypeAccelerators {
    [CmdletBinding()]
    param ()

    begin {}

    process {
        [psobject].Assembly.GetType("System.Management.Automation.TypeAccelerators")::get
    }

    end {}
}

function Open-Finder {
    [CmdletBinding()]
    param (
        [Parameter()]
        [ValidateNotNullOrEmpty()]
        [string]
        $DirectoryPath = (Get-Location).Path
    )

    begin {
        $resolvedDirectoryPath = Resolve-Path -Path $DirectoryPath
    }

    process {
        open -a finder $resolvedDirectoryPath
    }

    end {}
}

function Open-TextEdit {
    [CmdletBinding()]
    param (
        [Parameter()]
        [ValidateNotNullOrEmpty()]
        [string]
        $FilePath
    )

    begin {
        $resolvedFilePath = Resolve-Path -Path $FilePath
    }

    process {
        open -a TextEdit $resolvedFilePath
    }

    end {}
}

function Get-LocalCertificate {
    [CmdletBinding()]
    [OutputType()]
    param (
        [Parameter(Mandatory = $false)]
        [ValidateNotNullOrEmpty()]
        [string]
        $CertificateThumbprint,

        [Parameter(Mandatory = $false)]
        [System.Security.Cryptography.X509Certificates.StoreLocation]
        $StoreLocation = [System.Security.Cryptography.X509Certificates.StoreLocation]::CurrentUser,

        [Parameter(Mandatory = $false)]
        [System.Security.Cryptography.X509Certificates.StoreName]
        $StoreName = [System.Security.Cryptography.X509Certificates.StoreName]::My
    )

    begin {
        $x509Store = [System.Security.Cryptography.X509Certificates.X509Store]::new($StoreName, $StoreLocation)
        $x509Store.Open([System.Security.Cryptography.X509Certificates.OpenFlags]::ReadOnly)
    }

    process {
        if (-not [string]::IsNullOrEmpty($CertificateThumbprint)) {
            # Output
            $x509Store.Certificates.Find(
                [System.Security.Cryptography.X509Certificates.X509FindType]::FindByThumbprint,
                $CertificateThumbprint,
                $false
            )
        } else {
            # Output
            $x509Store.Certificates
        }
    }

    end {
        $x509Store.Close()
        $x509Store.Dispose()
    }
}

function Use-Pyenv {
    [CmdletBinding()]
    param (
        [Parameter()]
        [ValidateNotNullOrEmpty()]
        [string]
        $Version
    )

    begin {
        $pyenvRoot = "$HOME/.pyenv"
        $pyenvPython = "$pyenvRoot/versions/$Version/bin/python"
    }

    process {
        if (Test-Path -Path $pyenvPython) {
            $env:PATH = "$pyenvRoot/versions/$Version/bin:" + $env:PATH
            Write-Verbose -Message "Activated pyenv version $version"
        } else {
            Write-Verbose -Message "Python version $Version not found in pyenv."
        }
    }

    end {}
}

function Get-ParentItem {
    [CmdletBinding()]
    [OutputType([System.IO.DirectoryInfo])]
    param (
        [Parameter()]
        [ValidateNotNullOrEmpty()]
        [string[]]
        $Path = @( '.' )
    )

    begin {}

    process {
        foreach ($currentPath in $Path) {
            $parentPath = Split-Path -Path $currentPath -Parent
            if ($parentPath) {
                # Output
                Get-Item -Path $parentPath
            }
        }
    }

    end {}
}

function Find-ParentFilePath {
    [CmdletBinding()]
    [OutputType([string])]
    param (
        [Parameter(Mandatory)]
        [ValidateNotNullOrEmpty()]
        [string]
        $Name,

        [Parameter()]
        [ValidateNotNullOrEmpty()]
        [string]
        $Path = (Get-Location).Path
    )

    begin {}

    process {
        # Walk a local copy: assigning '' back to $Path would re-trigger
        # its ValidateNotNullOrEmpty attribute and throw at the root
        $current = $Path
        while ($current -and -not (Test-Path -Path (Join-Path -Path $current -ChildPath $Name))) {
            $current = Split-Path -Path $current -Parent
        }

        if ($current) {
            # Output
            Join-Path -Path $current -ChildPath $Name
        }
    }

    end {}
}

function global:Enter-PyenvDir {
    [CmdletBinding()]
    param ()

    begin {}

    process {
        if (Test-Path -Path '.python-version') {
            $pyversion = Get-Content -Path '.python-version'
            Use-Pyenv -Version $pyversion
        }
    }

    end {}
}

function global:Exit-PyenvDir {
    [CmdletBinding()]
    param ()

    begin {}

    process {
        # Reset PATH to remove the Python path
        $env:PATH = ($env:PATH -split ':') -notmatch "$HOME/.pyenv/versions/.*/bin" -join ':'
        Write-Verbose -Message 'Deactivated pyenv versions'
    }

    end {}
}

function Start-Caffeination {
    [CmdletBinding()]
    param (
        [Parameter()]
        [Alias('S')]
        [switch]
        $ScreenSaver
    )

    begin {}

    process {
        if ($ScreenSaver.IsPresent) {
            open -a /System/Library/CoreServices/ScreenSaverEngine.app
        }

        caffeinate -disu
    }

    end {}
}

function Get-ParallelThrottle {
    [CmdletBinding()]
    [OutputType([int])]
    param (
        [Parameter()]
        [ValidateSet('Mixed', 'CPU', 'IO')]
        [string]
        $Workload = 'Mixed',

        [Parameter()]
        [int]
        $Max = 64,

        [Parameter()]
        [int]
        $Min = 2
    )

    begin {
        $cores = [Environment]::ProcessorCount
    }

    process {
        $t = switch ($Workload) {
            'Mixed' {
                [math]::Ceiling($cores*1.5)
            }
            'CPU' {
                $cores
            }
            'IO' {
                [math]::Ceiling($cores*2)
            }
        }

        [math]::Min([math]::Max($t, $Min), $Max)
    }

    end {}
}

# A wrapper for Get-MsalToken to get a token for Microsoft Graph using delegated permissions.
# Supports all the same parameters as Get-MsalToken
function Get-MgAccessTokenDelegated {
    [CmdletBinding()]
    [OutputType([string])]
    param (
        [Parameter()]
        [ValidateNotNullOrEmpty()]
        [string]
        $ClientId = '14d82eec-204b-4c2f-b7e8-296a70dab67e', # Microsoft Graph PowerShell SDK Client ID

        [Parameter()]
        [ValidateNotNullOrEmpty()]
        [string]
        $TenantId,

        [Parameter()]
        [ValidateNotNullOrEmpty()]
        [string[]]
        $Scopes = @('https://graph.microsoft.com/.default')
    )

    begin {}

    process {
        # Check if tenant ID is provided, if it is, add it to. Get-MsalToken params
        $params = @{
            ClientId = $ClientId
            Scopes   = $Scopes
        }
        if ($TenantId) {
            $params.TenantId = $TenantId
        }

        # Get the token using Get-MsalToken
        $token = Get-MsalToken @params
        if ($null -eq $token) {
            Write-Error "Failed to retrieve Microsoft Graph token."
            return
        }

        # Output the token
        $token.AccessToken
    }

    end {}
}

function Connect-MgGraphWithAccessToken {
    [CmdletBinding()]
    [Diagnostics.CodeAnalysis.SuppressMessageAttribute(
        'PSAvoidUsingConvertToSecureStringWithPlainText', '',
        Justification = 'Connect-MgGraph requires a SecureString; the token arrives as a plaintext parameter'
    )]
    param (
        [Parameter(Mandatory)]
        [ValidateNotNullOrEmpty()]
        [string]
        $AccessToken
    )

    begin {
        # Convert the access token to a secure string
        $secureToken = ConvertTo-SecureString -String $AccessToken -AsPlainText -Force
    }

    process {
        # Connect to Microsoft Graph using the provided access token
        Connect-MgGraph -AccessToken $secureToken -ErrorAction Stop
    }

    end {}
}

function Get-MgUserDirectReportTransitive {
    [CmdletBinding()]
    [OutputType([object[]])]
    [Diagnostics.CodeAnalysis.SuppressMessageAttribute(
        'PSAvoidUsingConvertToSecureStringWithPlainText', '',
        Justification = 'Connect-MgGraph requires a SecureString; the token arrives as a plaintext parameter'
    )]
    param (
        [Parameter(Mandatory)]
        [ValidateNotNullOrEmpty()]
        [string]
        $UserId,

        [Parameter()]
        [ValidateNotNullOrEmpty()]
        [string]
        $AccessToken,

        [Parameter()]
        [switch]
        $Child
    )

    begin {
        # If an access token is provided, call Connect-MgGraph with it
        if ($AccessToken) {
            Connect-MgGraph -AccessToken (
                ConvertTo-SecureString -String $AccessToken -AsPlainText -Force
            ) -NoWelcome -ErrorAction Stop
        } else {
            # Otherwise, ensure the user is connected to Microsoft Graph
            if (-not (Get-MgContext)) {
                Write-Error "You must be connected to Microsoft Graph to use this function."
                return
            }
        }
    }

    process {
        $directReports = Get-MgUserDirectReport -UserId $UserId -All
        if ($directReports.Count -eq 0) {
            return
        }

        # Output the direct reports
        $directReports

        # If we're at the top level and have an access token, use parallel processing
        if ($AccessToken -and -not $Child) {
            # Create RunspacePool with one thread per direct report
            $throttleLimit = [math]::Min($directReports.Count, (Get-ParallelThrottle -Workload 'IO'))
            $runspacePool = [runspacefactory]::CreateRunspacePool(1, $throttleLimit)
            $runspacePool.Open()

            # Script block to execute in each runspace
            $scriptBlock = {
                param ($reportId, $accessToken)

                # Import the Profile module to access Get-MgUserDirectReportTransitive
                Import-Module -Name Profile

                # Get transitive reports recursively (synchronously in child calls)
                Get-MgUserDirectReportTransitive -UserId $reportId -AccessToken $accessToken -Child
            }

            $jobs = @()

            # Create PowerShell instances for each direct report
            foreach ($report in $directReports) {
                # Escape hatch to avoid infinite recursion
                if ($report.Id -eq $UserId) {
                    continue
                }

                $powerShell = [powershell]::Create()
                $powerShell.RunspacePool = $runspacePool
                $powerShell.AddScript($scriptBlock).AddParameter('reportId', $report.Id).AddParameter('accessToken', $AccessToken) | Out-Null

                $jobs += @{
                    PowerShell = $powerShell
                    AsyncResult = $powerShell.BeginInvoke()
                }
            }

            # Collect and emit results through pipeline
            try {
                foreach ($job in $jobs) {
                    # Wait for completion and emit results
                    $results = $job.PowerShell.EndInvoke($job.AsyncResult)
                    foreach ($result in $results) {
                        $result
                    }
                }
            } finally {
                # Clean up
                foreach ($job in $jobs) {
                    $job.PowerShell.Dispose()
                }

                $runspacePool.Close()
                $runspacePool.Dispose()
            }
        } else {
            # Sequential processing for child calls or when no access token
            foreach ($report in $directReports) {
                # Escape hatch to avoid infinite recursion
                if ($report.Id -eq $UserId) {
                    continue
                }

                # Recursively get transitive reports
                Get-MgUserDirectReportTransitive -UserId $report.Id -Child
            }
        }
    }

    end {}
}

function Start-Emacs {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {}

    process {
        # Launch through sh so Emacs is detached and silent, as in the other
        # shells: Start-Process cannot send both output streams to /dev/null.
        # A native command starts in PowerShell's current location, so Emacs
        # (and Treemacs) open rooted at the current directory.
        /bin/sh -c 'emacs "$@" >/dev/null 2>&1 &' emacsd @Arguments
    }

    end {}
}

function Open-EmacsClient {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {}

    process {
        # Open a GUI frame on the Emacs daemon, starting one if none is running
        # (--alternate-editor='').
        emacsclient --create-frame --no-wait --alternate-editor='' @Arguments
    }

    end {}
}

function Open-EmacsClientTerminal {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {}

    process {
        # Open a terminal frame on the Emacs daemon, starting one if needed.
        emacsclient --tty --alternate-editor='' @Arguments
    }

    end {}
}

function Open-LazyVim {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {}

    process {
        # A lone directory argument becomes the working directory, like
        # `code <dir>`, so the explorer, pickers, and LSP root there.
        if ($Arguments.Count -eq 1 -and (Test-Path -LiteralPath $Arguments[0] -PathType Container)) {
            Push-Location -LiteralPath $Arguments[0]
            try {
                nvim .
            } finally {
                Pop-Location
            }
        } else {
            nvim @Arguments
        }
    }

    end {}
}

function Get-GitDiff {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {}

    process {
        git diff @Arguments
    }

    end {}
}

function Get-GitDiffColored {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {}

    process {
        git diff --color=always @Arguments
    }

    end {}
}

function Get-GitStatus {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {}

    process {
        git status @Arguments
    }

    end {}
}

function Get-GitStatusColored {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {}

    process {
        git -c color.status=always status @Arguments
    }

    end {}
}

function Get-GitDiffStaged {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {}

    process {
        git diff --cached @Arguments
    }

    end {}
}

function Add-GitItem {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {}

    process {
        git add @Arguments
    }

    end {}
}

function Save-GitCommit {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {}

    process {
        git commit @Arguments
    }

    end {}
}

function Push-GitBranch {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {}

    process {
        git push @Arguments
    }

    end {}
}

function Update-GitBranch {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {}

    process {
        git pull @Arguments
    }

    end {}
}

function Switch-GitBranch {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {}

    process {
        git switch @Arguments
    }

    end {}
}

function Get-GitBranchAll {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {}

    process {
        git branch -a @Arguments
    }

    end {}
}

function Get-GitLog {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {}

    process {
        git log @Arguments
    }

    end {}
}

function Open-VSCode {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {
        $codeBin = (Get-Command code -CommandType Application -ErrorAction Stop).Source
    }

    process {
        # Find the first directory argument to locate extensions.json
        $projectDir = $null
        foreach ($arg in $Arguments) {
            if (Test-Path -Path $arg -PathType Container) {
                $projectDir = $arg
                break
            }
        }
        if (-not $projectDir) { $projectDir = '.' }

        $extensionsJson = Join-Path $projectDir '.vscode' 'extensions.json'

        if (-not (Test-Path $extensionsJson)) {
            & $codeBin @Arguments
            return
        }

        $wanted = (Get-Content $extensionsJson -Raw | ConvertFrom-Json).recommendations
        $installed = & $codeBin --list-extensions

        $disableFlags = @()
        foreach ($ext in $installed) {
            if ($ext -notin $wanted) {
                $disableFlags += '--disable-extension'
                $disableFlags += $ext
            }
        }

        # Warn if any recommended extension is manually disabled in workspace storage
        $sqlite3 = Get-Command sqlite3 -ErrorAction SilentlyContinue
        if ($sqlite3) {
            $absDir = (Resolve-Path $projectDir).Path
            $folderUri = "file://$absDir"
            $storageBase = Join-Path $HOME 'Library' 'Application Support' 'Code' 'User' 'workspaceStorage'
            if (Test-Path $storageBase) {
                foreach ($wsDir in Get-ChildItem -Path $storageBase -Directory) {
                    $wsJson = Join-Path $wsDir.FullName 'workspace.json'
                    if (-not (Test-Path $wsJson)) { continue }
                    $wsFolder = (Get-Content $wsJson -Raw | ConvertFrom-Json).folder
                    if ($wsFolder -eq $folderUri) {
                        $db = Join-Path $wsDir.FullName 'state.vscdb'
                        if (-not (Test-Path $db)) { break }
                        $disabledJson = & $sqlite3.Source $db `
                            "SELECT value FROM ItemTable WHERE key = 'extensionsIdentifiers/disabled';" 2>$null
                        if (-not $disabledJson -or $disabledJson -eq '[]') { break }
                        $disabledList = $disabledJson | ConvertFrom-Json
                        foreach ($w in $wanted) {
                            $wLower = $w.ToLower()
                            if ($disabledList | Where-Object { $_.id.ToLower() -eq $wLower }) {
                                Write-Warning "Extension '$w' is recommended but manually disabled in VS Code workspace storage."
                                Write-Warning "  Fix: open VS Code, re-enable it, or clear workspace storage state."
                            }
                        }
                        break
                    }
                }
            }
        }

        & $codeBin @disableFlags @Arguments
    }

    end {}
}

function Restart-GlobalProtect {
    [CmdletBinding()]
    param ()

    begin {}

    process {
        $guiTarget   = "gui/$(id -u)"
        $pangpaLabel = 'com.paloaltonetworks.gp.pangpa'
        $pangpsLabel = 'com.paloaltonetworks.gp.pangps'
        $pangpaPlist = '/Library/LaunchAgents/com.paloaltonetworks.gp.pangpa.plist'
        $pangpsPlist = '/Library/LaunchAgents/com.paloaltonetworks.gp.pangps.plist'

        Write-Host 'Restarting GlobalProtect...'

        # Stop services (only if loaded)
        launchctl list $pangpaLabel *> $null
        if ($LASTEXITCODE -eq 0) {
            Write-Host "  Stopping $pangpaLabel..."
            sudo launchctl bootout $guiTarget $pangpaPlist 2> $null
        } else {
            Write-Host "  $pangpaLabel not loaded, skipping stop"
        }

        launchctl list $pangpsLabel *> $null
        if ($LASTEXITCODE -eq 0) {
            Write-Host "  Stopping $pangpsLabel..."
            sudo launchctl bootout $guiTarget $pangpsPlist 2> $null
        } else {
            Write-Host "  $pangpsLabel not loaded, skipping stop"
        }

        # Kill lingering processes (only if running)
        foreach ($proc in 'PanGPA', 'PanGPS', 'GlobalProtect') {
            pgrep -x $proc *> $null
            if ($LASTEXITCODE -eq 0) {
                Write-Host "  Killing $proc process..."
                sudo pkill -x $proc 2> $null
            }
        }

        Write-Host '  Waiting for cleanup...'
        Start-Sleep -Seconds 2

        # Start services (only if not already loaded)
        launchctl list $pangpsLabel *> $null
        if ($LASTEXITCODE -ne 0) {
            Write-Host "  Starting $pangpsLabel..."
            sudo launchctl bootstrap $guiTarget $pangpsPlist
        } else {
            Write-Host "  $pangpsLabel already running"
        }

        launchctl list $pangpaLabel *> $null
        if ($LASTEXITCODE -ne 0) {
            Write-Host "  Starting $pangpaLabel..."
            sudo launchctl bootstrap $guiTarget $pangpaPlist
        } else {
            Write-Host "  $pangpaLabel already running"
        }

        Write-Host '  Waiting for services to initialize...'
        Start-Sleep -Seconds 2

        # Open app (only if not running)
        pgrep -x GlobalProtect *> $null
        if ($LASTEXITCODE -ne 0) {
            Write-Host '  Opening GlobalProtect app...'
            open -a /Applications/GlobalProtect.app
        } else {
            Write-Host '  GlobalProtect app already running'
        }

        Write-Host 'GlobalProtect restart complete.'
    }

    end {}
}

function Start-CursorAgent {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {
        $cursorAgent = (
            Get-Command cursor-agent -CommandType Application -ErrorAction Stop | Select-Object -First 1
        ).Source
    }

    process {
        # Homebrew re-stamps com.apple.quarantine on cursor-cli's unsigned native
        # .node modules on every upgrade, so macOS Gatekeeper blocks them on load.
        # Clear it first (fast no-op unless actually flagged), then hand off.
        if (Get-Command cursor-dequarantine -ErrorAction SilentlyContinue) {
            cursor-dequarantine
        }

        & $cursorAgent @Arguments
    }

    end {}
}

function Start-ClaudeBox {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {
        $claudeBox = Join-Path -Path $HOME -ChildPath '.agents/skills/devcontainer/scripts/claude-box'
    }

    process {
        # Runs Claude Code for the current repo inside its devcontainer; the
        # script itself decides which config to use and layers the mounts.
        & $claudeBox @Arguments
    }

    end {}
}

function Start-ClaudeFable {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {
        $claude = (
            Get-Command claude -CommandType Application -ErrorAction Stop | Select-Object -First 1
        ).Source
    }

    process {
        & $claude --model fable @Arguments
    }

    end {}
}

function Start-ClaudeOpus {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {
        $claude = (
            Get-Command claude -CommandType Application -ErrorAction Stop | Select-Object -First 1
        ).Source
    }

    process {
        & $claude --model opus @Arguments
    }

    end {}
}

function Start-ClaudeSonnet {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {
        $claude = (
            Get-Command claude -CommandType Application -ErrorAction Stop | Select-Object -First 1
        ).Source
    }

    process {
        & $claude --model sonnet @Arguments
    }

    end {}
}

function Start-ClaudeHaiku {
    [CmdletBinding()]
    param (
        [Parameter(ValueFromRemainingArguments)]
        [string[]]
        $Arguments
    )

    begin {
        $claude = (
            Get-Command claude -CommandType Application -ErrorAction Stop | Select-Object -First 1
        ).Source
    }

    process {
        & $claude --model haiku @Arguments
    }

    end {}
}

# Create aliases
New-Alias -Name openremote -Value Open-GitRemoteUrl
New-Alias -Name syncremote -Value Sync-GitRemote
New-Alias -Name finder -Value Open-Finder
New-Alias -Name textedit -Value Open-TextEdit
New-Alias -Name caf -Value Start-Caffeination
New-Alias -Name restart_globalprotect -Value Restart-GlobalProtect
New-Alias -Name emacsd -Value Start-Emacs
New-Alias -Name ec -Value Open-EmacsClient
New-Alias -Name et -Value Open-EmacsClientTerminal
New-Alias -Name lvim -Value Open-LazyVim
New-Alias -Name gd -Value Get-GitDiff
New-Alias -Name gdc -Value Get-GitDiffColored
New-Alias -Name gs -Value Get-GitStatus
New-Alias -Name gsc -Value Get-GitStatusColored
New-Alias -Name gds -Value Get-GitDiffStaged
New-Alias -Name ga -Value Add-GitItem
New-Alias -Name gcom -Value Save-GitCommit
New-Alias -Name gpu -Value Push-GitBranch
New-Alias -Name gpl -Value Update-GitBranch
New-Alias -Name gsw -Value Switch-GitBranch
New-Alias -Name gba -Value Get-GitBranchAll
New-Alias -Name glog -Value Get-GitLog
New-Alias -Name code -Value Open-VSCode
New-Alias -Name cursor-agent -Value Start-CursorAgent
New-Alias -Name claude-box -Value Start-ClaudeBox
New-Alias -Name claudef -Value Start-ClaudeFable
New-Alias -Name claudeo -Value Start-ClaudeOpus
New-Alias -Name claudes -Value Start-ClaudeSonnet
New-Alias -Name claudeh -Value Start-ClaudeHaiku

# Export functions and aliases
Export-ModuleMember -Function @(
    'Open-GitRemoteUrl',
    'Sync-GitRemote',
    'Get-TypeAccelerators',
    'Open-Finder',
    'Open-TextEdit',
    'Get-LocalCertificate',
    'Use-Pyenv',
    'Get-ParentItem',
    'Find-ParentFilePath',
    'Enter-PyenvDir',
    'Exit-PyenvDir',
    'Start-Caffeination',
    'Get-MgAccessTokenDelegated',
    'Connect-MgGraphWithAccessToken',
    'Get-MgUserDirectReportTransitive',
    'Start-Emacs',
    'Open-EmacsClient',
    'Open-EmacsClientTerminal',
    'Open-LazyVim',
    'Get-GitDiff',
    'Get-GitDiffColored',
    'Get-GitStatus',
    'Get-GitStatusColored',
    'Get-GitDiffStaged',
    'Add-GitItem',
    'Save-GitCommit',
    'Push-GitBranch',
    'Update-GitBranch',
    'Switch-GitBranch',
    'Get-GitBranchAll',
    'Get-GitLog',
    'Open-VSCode',
    'Restart-GlobalProtect',
    'Start-CursorAgent',
    'Start-ClaudeBox',
    'Start-ClaudeFable',
    'Start-ClaudeOpus',
    'Start-ClaudeSonnet',
    'Start-ClaudeHaiku'
) -Alias @(
    'openremote',
    'syncremote',
    'finder',
    'textedit',
    'caf',
    'emacsd',
    'ec',
    'et',
    'lvim',
    'gd',
    'gdc',
    'gs',
    'gsc',
    'gds',
    'ga',
    'gcom',
    'gpu',
    'gpl',
    'gsw',
    'gba',
    'glog',
    'code',
    'restart_globalprotect',
    'cursor-agent',
    'claude-box',
    'claudef',
    'claudeo',
    'claudes',
    'claudeh'
)
