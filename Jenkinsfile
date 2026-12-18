pipeline {
    agent any

    environment {
        DOCKER_USER = 'saadrafiqcuteboy'
        IMAGE_TAG = "${env.BUILD_NUMBER}"
        KUBECONFIG = '/var/lib/jenkins/.kube/config'
        CHROME_BIN = '/usr/bin/google-chrome'
    }

    options {
        timestamps()
        disableConcurrentBuilds()
    }

    stages {
        stage('Code Fetch') {
            steps {
                checkout scm
                sh '''
                    echo "=== CODE FETCH SUMMARY ==="
                    echo "Repository URL : $(git config --get remote.origin.url)"
                    echo "Git Branch     : $(git rev-parse --abbrev-ref HEAD)"
                    echo "Commit SHA     : $(git rev-parse --short HEAD)"
                    echo "Commit Author  : $(git log -1 --pretty=%an)"
                    echo "Commit Message : $(git log -1 --pretty=%s)"
                    git status -s
                '''
            }
        }

        stage('Code Build') {
            steps {
                script {
                    docker.image('python:3.11-slim').inside('-u root') {
                        sh '''
                            set -e
                            for svc in catalog orders frontend; do
                                echo ">>> Building and validating dependencies for services/${svc}"
                                pip install --no-cache-dir -r services/${svc}/requirements.txt
                                python -m py_compile services/${svc}/*.py
                            done
                        '''
                    }
                }
            }
        }

        stage('Unit Testing') {
            steps {
                script {
                    docker.image('python:3.11-slim').inside('-u root') {
                        sh '''
                            set -e
                            mkdir -p test-results
                            pip install --no-cache-dir -r services/catalog/requirements.txt \
                                -r services/orders/requirements.txt \
                                -r services/frontend/requirements.txt
                            pytest services/ -v --junitxml=test-results/unit-tests.xml
                            chmod -R 777 test-results .pytest_cache || true
                        '''
                    }
                }
            }
            post {
                always {
                    junit allowEmptyResults: false, testResults: 'test-results/unit-tests.xml'
                }
            }
        }

        stage('Docker Image Creation') {
            steps {
                withCredentials([usernamePassword(
                    credentialsId: 'dockerhub-creds',
                    usernameVariable: 'DH_USER',
                    passwordVariable: 'DH_PASS'
                )]) {
                    sh '''
                        set -e
                        echo "$DH_PASS" | docker login -u "$DH_USER" --password-stdin
                        for svc in catalog orders frontend; do
                            docker build -t ${DOCKER_USER}/cloudmart-${svc}:${IMAGE_TAG} -t ${DOCKER_USER}/cloudmart-${svc}:latest services/${svc}
                            docker push ${DOCKER_USER}/cloudmart-${svc}:${IMAGE_TAG}
                            docker push ${DOCKER_USER}/cloudmart-${svc}:latest
                        done
                    '''
                }
            }
        }

        stage('Functional Testing') {
            steps {
                sh '''
                    set -e
                    mkdir -p functional-results screenshots
                    cleanup_compose() {
                        docker compose down -v --remove-orphans || true
                    }
                    trap cleanup_compose EXIT

                    IMAGE_TAG=${IMAGE_TAG} DOCKER_USER=${DOCKER_USER} docker compose up -d
                    echo "Waiting for CloudMart storefront on http://localhost:15000..."
                    READY=0
                    for i in $(seq 1 36); do
                        if curl -sf http://localhost:15000/health | grep -q healthy && \
                           curl -sf http://localhost:15000/ | grep -q "Cloud Laptop Pro 16"; then
                            READY=1
                            break
                        fi
                        sleep 5
                    done
                    if [ "$READY" -ne 1 ]; then
                        docker compose logs
                        exit 1
                    fi

                    APP_URL=http://localhost:15000 /opt/devops-venv/bin/pytest tests/functional/ -v --junitxml=functional-results/functional-tests.xml
                '''
            }
            post {
                always {
                    archiveArtifacts artifacts: 'screenshots/*.png', allowEmptyArchive: true
                    junit allowEmptyResults: true, testResults: 'functional-results/functional-tests.xml'
                }
            }
        }

        stage('Kubernetes Deployment') {
            steps {
                sh '''
                    set -e
                    rm -rf rendered_k8s
                    mkdir -p rendered_k8s
                    for f in k8s/*.yaml; do
                        sed -e "s/__DOCKER_USER__/${DOCKER_USER}/g" \
                            -e "s/__IMAGE_TAG__/${IMAGE_TAG}/g" \
                            "$f" > "rendered_k8s/$(basename "$f")"
                    done

                    kubectl apply -f rendered_k8s/postgres.yaml
                    kubectl rollout status deployment/postgres --timeout=180s

                    kubectl apply -f rendered_k8s/catalog.yaml
                    kubectl apply -f rendered_k8s/orders.yaml
                    kubectl apply -f rendered_k8s/frontend.yaml
                    kubectl apply -f rendered_k8s/hpa.yaml

                    kubectl rollout status deployment/catalog --timeout=180s
                    kubectl rollout status deployment/orders --timeout=180s
                    kubectl rollout status deployment/frontend --timeout=180s

                    kubectl get deployments,services,pods,pv,pvc,hpa -o wide
                '''
            }
        }

        stage('Prometheus & Grafana Monitoring') {
            steps {
                sh '''
                    set -e
                    helm repo add prometheus-community https://prometheus-community.github.io/helm-charts || true
                    helm repo update
                    helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
                        -n monitoring --create-namespace \
                        -f monitoring/prometheus-values.yaml \
                        --wait --timeout 10m
                    kubectl get pods,svc -n monitoring -o wide
                '''
            }
        }

        stage('Cleanup') {
            steps {
                timeout(time: 45, unit: 'MINUTES') {
                    input message: 'Verification Gate: Approve Stage 8 Cleanup?', ok: 'Approve Cleanup'
                }
                sh '''
                    set -e
                    echo "=== STAGE 8: REMOVING MONITORING & KUBERNETES RESOURCES ==="
                    helm uninstall monitoring -n monitoring || true
                    kubectl delete namespace monitoring --ignore-not-found=true --wait=false
                    kubectl delete -f rendered_k8s/hpa.yaml --ignore-not-found=true
                    kubectl delete -f rendered_k8s/frontend.yaml --ignore-not-found=true
                    kubectl delete -f rendered_k8s/orders.yaml --ignore-not-found=true
                    kubectl delete -f rendered_k8s/catalog.yaml --ignore-not-found=true
                    kubectl delete -f rendered_k8s/postgres.yaml --ignore-not-found=true

                    echo "=== REMOVING CLOUDMART DOCKER CONTAINERS & LOCAL IMAGES ==="
                    docker compose down -v --remove-orphans || true
                    docker rm -f cloudmart-postgres cloudmart-catalog cloudmart-orders cloudmart-frontend 2>/dev/null || true
                    for img in $(docker images --format '{{.Repository}}:{{.Tag}}' | grep "${DOCKER_USER}/cloudmart-" || true); do
                        docker rmi -f "$img" || true
                    done

                    echo "=== POST-CLEANUP VERIFICATION ==="
                    kubectl get all
                    kubectl get pv,pvc,hpa
                    docker images | grep cloudmart || echo "No local cloudmart Docker images remaining."
                '''
            }
        }
    }
}
