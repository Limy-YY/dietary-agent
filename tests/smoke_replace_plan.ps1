# smoke_replace_plan.ps1
# 「固定方案 -> 再固定同期方案 -> 替换」回归冒烟（BUG-083）
# 用法：
#   powershell -NoProfile -ExecutionPolicy Bypass -File tests\smoke_replace_plan.ps1
#   powershell ... -File tests\smoke_replace_plan.ps1 -BaseUrl http://127.0.0.1:8000   # 本地后端
#   powershell ... -File tests\smoke_replace_plan.ps1 -DayOffset 90                  # 换个日期窗
#
# 只读接口 + 游客账号，不碰已有用户数据：每次运行新建一个游客，生成自己的方案。
# 依赖：后端可达（默认走 deploy 栈 8088 的 nginx 反代）。
# 退出码：0 全部通过；1 断言失败；2 运行异常。

param(
    [string]$BaseUrl = 'http://127.0.0.1:8088',
    [int]$DayOffset = 60
)

$ErrorActionPreference = 'Stop'
$script:failed = 0

function Step([string]$msg) { Write-Host "`n== $msg ==" -ForegroundColor Cyan }

function Check([string]$name, [bool]$ok, [string]$detail = '') {
    if ($ok) {
        Write-Host "  [PASS] $name" -ForegroundColor Green
    } else {
        $script:failed++
        Write-Host "  [FAIL] $name $detail" -ForegroundColor Red
    }
}

function Invoke-Api([string]$Method, [string]$Path, [object]$Body, [string]$Token) {
    $headers = @{}
    if ($Token) { $headers['Authorization'] = "Bearer $Token" }
    $req = @{
        Method      = $Method
        Uri         = "$BaseUrl$Path"
        Headers     = $headers
        ContentType = 'application/json; charset=utf-8'
        TimeoutSec  = 180
    }
    if ($null -ne $Body) {
        $req['Body'] = [System.Text.Encoding]::UTF8.GetBytes(($Body | ConvertTo-Json -Depth 10 -Compress))
    }
    try {
        $resp = Invoke-RestMethod @req
        return @{ HttpStatus = 200; Json = $resp }
    } catch {
        $status = 0
        $json = $null
        if ($_.Exception.Response) {
            $status = [int]$_.Exception.Response.StatusCode
        }
        if ($_.ErrorDetails -and $_.ErrorDetails.Message) {
            try { $json = $_.ErrorDetails.Message | ConvertFrom-Json } catch { $json = $null }
        }
        return @{ HttpStatus = $status; Json = $json; Raw = $_.Exception.Message }
    }
}

try {
    Step "0. 后端可达性 $BaseUrl/api/health"
    $health = Invoke-Api 'GET' '/api/health' $null $null
    if ($health.Json -and $health.Json.status -eq 'ok') {
        Write-Host "  health: $($health.Json | ConvertTo-Json -Compress -Depth 5)"
    } else {
        throw "后端不可达或 health 非 ok：$($health.Raw)"
    }

    Step '1. 游客登录拿 token'
    $guest = Invoke-Api 'POST' '/api/auth/guest' @{} $null
    $token = $guest.Json.data.token
    if (-not $token) { throw "游客登录失败：$($guest.Json | ConvertTo-Json -Compress -Depth 5)" }
    Write-Host "  user_id: $($guest.Json.data.user.user_id)"

    Step '1b. 新建游客档案（生成方案要求先建档）'
    $profileBody = @{
        gender         = '男'
        age            = 30
        height_cm      = 175
        weight_kg      = 70
        goal_code      = 'maintain'
        activity_level = '久坐少动'
        conditions     = @{}
        allergies      = @()
    }
    $profileResp = Invoke-Api 'PUT' '/api/profile' $profileBody $token
    Check '建档成功' ($profileResp.HttpStatus -eq 200) "http=$($profileResp.HttpStatus) body=$($profileResp.Json | ConvertTo-Json -Compress -Depth 5)"

    $day = (Get-Date).Date.AddDays($DayOffset).ToString('yyyy-MM-dd')
    $genBody = @{
        start_date     = $day
        end_date       = $day
        meal_types     = @('早', '午', '晚')
        candidates_per_slot = 2
        variation_seed = (Get-Random -Minimum 1 -Maximum 2147483646)
    }

    Step "2. 生成方案 A（$day，游客，一日）"
    $genA = Invoke-Api 'POST' '/api/meal-plan/week/generate' $genBody $token
    $planA = $genA.Json.data
    if (-not $planA.meal_plan_id) { throw "生成 A 失败：$($genA.Json | ConvertTo-Json -Compress -Depth 8)" }
    Write-Host "  planA=$($planA.meal_plan_id) status=$($planA.status) slots=$($planA.slots.Count)"
    Check 'A 生成后为 candidates' ($planA.status -eq 'candidates')

    Step '3. 固定方案 A'
    $fixA = Invoke-Api 'POST' '/api/meal-plan/week/fix' @{ meal_plan_id = $planA.meal_plan_id; replace = $false } $token
    Check 'A 固定返回 200' ($fixA.HttpStatus -eq 200) "http=$($fixA.HttpStatus) body=$($fixA.Json | ConvertTo-Json -Compress -Depth 5)"
    if ($fixA.HttpStatus -ne 200) { throw 'A 固定失败，后续无法测替换' }
    Check 'A 状态为 fixed' ($fixA.Json.data.status -eq 'fixed')

    Step "4. 生成同日期方案 B（$day）"
    $genBody2 = @{
        start_date     = $day
        end_date       = $day
        meal_types     = @('早', '午', '晚')
        candidates_per_slot = 2
        variation_seed = (Get-Random -Minimum 1 -Maximum 2147483646)
    }
    $genB = Invoke-Api 'POST' '/api/meal-plan/week/generate' $genBody2 $token
    $planB = $genB.Json.data
    if (-not $planB.meal_plan_id) { throw "生成 B 失败：$($genB.Json | ConvertTo-Json -Compress -Depth 8)" }
    Write-Host "  planB=$($planB.meal_plan_id) status=$($planB.status)"
    Check 'B 与 A 不同' ($planB.meal_plan_id -ne $planA.meal_plan_id)

    Step '5. 不带 replace 固定 B：应报冲突（2005 / HTTP 409）且不落库'
    $conflict = Invoke-Api 'POST' '/api/meal-plan/week/fix' @{ meal_plan_id = $planB.meal_plan_id; replace = $false } $token
    Check '冲突返回 HTTP 409' ($conflict.HttpStatus -eq 409) "http=$($conflict.HttpStatus)"
    Check '业务码 2005' ($conflict.Json.code -eq 2005) "code=$($conflict.Json.code) msg=$($conflict.Json.message)"
    $stillCandidates = Invoke-Api 'GET' "/api/meal-plan/$($planB.meal_plan_id)" $null $token
    Check '冲突后 B 仍为 candidates（未误固定）' ($stillCandidates.Json.data.status -eq 'candidates') "status=$($stillCandidates.Json.data.status)"

    Step '6. 带 replace=true 固定 B：应成功并取代 A'
    $replace = Invoke-Api 'POST' '/api/meal-plan/week/fix' @{ meal_plan_id = $planB.meal_plan_id; replace = $true } $token
    Check '替换返回 200' ($replace.HttpStatus -eq 200) "http=$($replace.HttpStatus) body=$($replace.Json | ConvertTo-Json -Compress -Depth 8)"
    if ($replace.HttpStatus -ne 200) { throw '替换失败（BUG-083 未修复或迁移未应用）' }
    Check 'B 状态为 fixed' ($replace.Json.data.status -eq 'fixed')

    $getA = Invoke-Api 'GET' "/api/meal-plan/$($planA.meal_plan_id)" $null $token
    Check 'A 已被取代（status=superseded）' ($getA.Json.data.status -eq 'superseded') "status=$($getA.Json.data.status)"
    Check 'A 的 fixed_at 已清空' ($null -eq $getA.Json.data.fixed_at) "fixed_at=$($getA.Json.data.fixed_at)"

    Step '7. 当前方案应为 B'
    $cur = Invoke-Api 'GET' '/api/meal-plan/current' $null $token
    Check 'current = planB' ($cur.Json.data.meal_plan_id -eq $planB.meal_plan_id) "current=$($cur.Json.data.meal_plan_id)"

    Write-Host ''
    if ($script:failed -eq 0) {
        Write-Host 'ALL PASS' -ForegroundColor Green
        exit 0
    }
    Write-Host "$($script:failed) check(s) FAILED" -ForegroundColor Red
    exit 1
} catch {
    Write-Host "`nERROR: $($_.Exception.Message)" -ForegroundColor Red
    exit 2
}
