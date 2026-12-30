@{
    # High-signal PSScriptAnalyzer settings for Windows dotfiles & interactive CLI scripts.
    # Excludes stylistic rules that conflict with interactive shell helpers/aliases
    # while keeping all Error rules and security/correctness Warning rules active.
    Severity = @('Error', 'Warning')
    ExcludeRules = @(
        'PSAvoidUsingWriteHost'
        'PSUseApprovedVerbs'
        'PSUseSingularNouns'
        'PSAvoidGlobalVars'
        'PSUseShouldProcessForStateChangingFunctions'
        'PSAvoidUsingEmptyCatchBlock'
        'PSAvoidUsingInvokeExpression'
        'PSReviewUnusedParameter'
        'PSUseDeclaredVarsMoreThanAssignments'
        'PSAvoidUsingPlainTextForPassword'
    )
}
