# PowerShell Profile Module

`.config/powershell/Modules/Profile/1.0.0/Profile.psm1`:

Custom functions beyond shell aliases:

- `Get-TypeAccelerators` - List PowerShell type accelerators
- `Get-LocalCertificate` - Query local certificate store
- `Use-Pyenv` / `Enter-PyenvDir` / `Exit-PyenvDir` - pyenv integration
- `Get-ParentItem` / `Find-ParentFilePath` - Path traversal utilities
- `Get-ParallelThrottle` - Calculate optimal parallelism
- `Get-MgAccessTokenDelegated` - Microsoft Graph token acquisition
- `Connect-MgGraphWithAccessToken` - Graph SDK connection
- `Get-MgUserDirectReportTransitive` - Recursive org chart traversal
