if [[ -e ~/Dropbox/Docs/OpenAIAPIToken ]]; then
	OPENAI_API_KEY=$(cat ~/Dropbox/Docs/OpenAIAPIToken)
	export OPENAI_API_KEY
fi

if [[ -e ~/Dropbox/Docs/AnthropicAPIToken ]]; then
	ANTHROPIC_API_KEY=$(cat ~/Dropbox/Docs/AnthropicAPIToken)
	export ANTHROPIC_API_KEY
	export CLAUDE_API_KEY=$ANTHROPIC_API_KEY
fi

if [[ -e ~/Dropbox/Docs/DeepSeekToken ]]; then
	DEEPSEEK_API_KEY=$(cat ~/Dropbox/Docs/DeepSeekToken)
	export DEEPSEEK_API_KEY
fi

if [[ -e ~/Dropbox/Docs/ZAIToken ]]; then
	ZAI_API_KEY=$(cat ~/Dropbox/Docs/ZAIToken)
	export ZAI_API_KEY
fi

export AICHAT_CONFIG_DIR=$HOME/.config/aichat
export LLM_MODEL=claude-4-sonnet
export LLM_SESSION=default

# Rex can show a pi session from another Mac without SSH variables, so pi
# would only copy to the clipboard of the machine it runs on. Also send
# copies through the terminal (OSC 52) to reach the viewing Mac's clipboard.
export PI_CLIPBOARD_OSC52=1

function llm-set-session() {
	LLM_SESSION="$1"
}
function llm-get-session() {
	echo "$LLM_SESSION"
}

alias llm="aichat -s \$LLM_SESSION"
alias llm-sh="aichat -e"
alias llmdoc="cat <<'EOF' | llm "

function gpt() {
    theme=$(cat ~/.config/kitty/current-theme.conf | head -n 1 | tr -d ' ' | tr -d '#')
    if [[ $theme == 'light' ]]; then
        chatblade -c 'gpt-4o' --theme 'paraiso-light' "$@"
    else
        chatblade -c 'gpt-4o' "$@"
    fi
}

alias gptdoc="cat <<'EOF' | gpt "

if which pi-bolt &> /dev/null; then
	alias pi="pi-bolt"
fi

# Work machines: Pi on AWS Bedrock, using whichever profile this machine has.
#   bedrock-cert   - cert auth via `things bedrock enroll` (~/.aws/config)
#   claude-bedrock - static key from `things bedrock rotate` (~/.aws/credentials)
# No matching profile (non-work machine) -> no alias.
_pi_bedrock() {
	local aws_profile="$1"
	local model="${PI_BEDROCK_MODEL:-global.openai.gpt-6.2-sol}"
	shift
	AWS_PROFILE="$aws_profile" AWS_REGION=us-east-1 \
		PI_PLAN_MODE_PLAN_PROVIDER=amazon-bedrock \
		PI_PLAN_MODE_PLAN_MODEL="$model" \
		PI_PLAN_MODE_PLAN_THINKING=high \
		PI_PLAN_MODE_EXEC_PROVIDER=amazon-bedrock \
		PI_PLAN_MODE_EXEC_MODEL="$model" \
		PI_PLAN_MODE_EXEC_THINKING=high \
		pi --model "amazon-bedrock/$model" --thinking high "$@"
}
_pi_bedrock_profile=""
if grep -qs '^\[profile bedrock-cert\]' ~/.aws/config; then
	_pi_bedrock_profile=bedrock-cert
elif grep -qs '^\[claude-bedrock\]' ~/.aws/credentials; then
	_pi_bedrock_profile=claude-bedrock
fi
if [ -n "$_pi_bedrock_profile" ]; then
	alias pi-bedrock="_pi_bedrock $_pi_bedrock_profile"
fi
unset _pi_bedrock_profile
