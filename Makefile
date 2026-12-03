SESSION  := skatezone-dev
NETWORK  := sam-local
ENDPOINT := http://localhost:8000
API      := http://127.0.0.1:3000

export AWS_ACCESS_KEY_ID     := local
export AWS_SECRET_ACCESS_KEY := local
export AWS_DEFAULT_REGION    := sa-east-1

.PHONY: all install aws_cli aws_sam_cli pulumi uv shell dev up logs wait-table seed build api scan stop clean test test-back test-front

all: install

## ---- Setup de Ferramentas CLI ----------------------------------------------------
install: aws_cli aws_sam_cli pulumi uv shell

aws_cli:
	curl -sL "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "awscliv2.zip"
	unzip awscliv2.zip
	rm -rf ~/.aws-cli
	./aws/install -i ~/.aws-cli -b ~/.local/bin
	rm -f awscliv2.zip
	rm -rf aws

aws_sam_cli:
	curl -sL https://github.com/aws/aws-sam-cli/releases/latest/download/aws-sam-cli-linux-x86_64.zip -o aws-sam-cli-linux-x86_64.zip
	unzip aws-sam-cli-linux-x86_64.zip -d sam-installation
	rm -rf ~/.aws-sam-cli
	./sam-installation/install -i ~/.aws-sam-cli -b ~/.local/bin
	rm -f aws-sam-cli-linux-x86_64.zip
	rm -rf sam-installation

pulumi:
	curl -fsSL https://get.pulumi.com | sh

uv:
	curl -LsSf https://astral.sh/uv/install.sh | sh

shell:
	echo "complete -C $${HOME}/.local/bin/aws_completer aws" > $${HOME}/.bashrc
	echo "export PATH=$${PATH}:$${HOME}/.local/bin:$${HOME}/.pulumi/bin" >> $${HOME}/.bashrc

## ---- Tmux Layout & Ambiente Local ------------------------------------------------
dev:
	@if tmux has-session -t $(SESSION) 2>/dev/null; then \
		exec tmux attach -t $(SESSION); \
	fi; \
	tmux new-session -d -s $(SESSION) -c "$(CURDIR)"; \
	TOP=$$(tmux display-message -p -t $(SESSION) '#{pane_id}'); \
	RIGHT=$$(tmux split-window -h -t $$TOP -c "$(CURDIR)" -P -F '#{pane_id}'); \
	BOTTOM=$$(tmux split-window -v -t $$TOP -c "$(CURDIR)" -P -F '#{pane_id}'); \
	tmux send-keys -t $$TOP    "make up logs" C-m; \
	tmux send-keys -t $$BOTTOM "make api" C-m; \
	tmux send-keys -t $$RIGHT  "clear" C-m; \
	tmux select-pane -t $$RIGHT; \
	exec tmux attach -t $(SESSION)

up:
	cd aws-sam && docker compose down && docker compose up -d

logs:
	cd aws-sam && docker compose logs -f

wait-table:
	@echo "Aguardando criacao das tabelas no DynamoDB..."
	@until cd aws-sam && docker compose logs create-table 2>/dev/null | grep -q 'TABLE EVENTS CREATED'; do sleep 1; done

seed: wait-table
	@until curl -s -o /dev/null http://localhost:8000; do sleep 1; done
	cd aws-sam && uv run --with boto3 python seed.py

build:
	cd aws-sam && sam build

api: seed build
	cd aws-sam && sam local start-api --env-vars env.json --docker-network $(NETWORK)

scan:
	aws dynamodb scan --table-name tracks --endpoint-url $(ENDPOINT)

stop:
	cd aws-sam && docker compose down
	-tmux kill-session -t $(SESSION)

clean: stop
	rm -rf aws-sam/.aws-sam

## ---- Testes automatizados --------------------------------------------------------
test: test-back test-front

test-back:
	cd aws-sam && python3 -m unittest discover -s tests -v

test-front:
	cd pulumi/web-react && npm test
