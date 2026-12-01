pipeline {
    agent any

    triggers {
        githubPush()
        pollSCM('H/2 * * * *')
    }

    environment {
        DOCKER_IMAGE   = "vanshdhaka/cloud-native-notes"
        IMAGE_TAG      = "1.0.${BUILD_NUMBER}"
        SONAR_HOST_URL = "http://sonarqube:9000"
    }

    options {
        timestamps()
        buildDiscarder(logRotator(numToKeepStr: '10'))
        disableConcurrentBuilds()
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Unit Tests & Coverage Report') {
            steps {
                sh '''
                    set -e
                    mkdir -p reports
                    python3 -m venv .venv
                    . .venv/bin/activate
                    pip install --upgrade pip
                    pip install -r requirements.txt
                    pytest -v \
                      --cov=app \
                      --cov-report=term-missing \
                      --cov-report=xml:reports/coverage.xml \
                      --cov-report=html:reports/htmlcov \
                      --junitxml=reports/junit.xml
                '''
            }
        }

        stage('Trivy Filesystem & IaC Scan') {
            steps {
                sh '''
                    set -e
                    trivy fs \
                      --scanners vuln,secret,misconfig \
                      --severity HIGH,CRITICAL \
                      --skip-dirs .venv,reports \
                      --format table \
                      --output reports/trivy-fs-report.txt \
                      .
                    cat reports/trivy-fs-report.txt
                '''
            }
        }

        stage('SonarQube Code Analysis & Quality Gate') {
            steps {
                withCredentials([string(credentialsId: 'sonar-token', variable: 'SONAR_TOKEN')]) {
                    sh '''
                        set -e
                        sonar-scanner \
                          -Dsonar.host.url="${SONAR_HOST_URL}" \
                          -Dsonar.token="${SONAR_TOKEN}"

                        CE_TASK_URL=$(grep '^ceTaskUrl=' .scannerwork/report-task.txt | cut -d'=' -f2-)
                        echo "Waiting for SonarQube Compute Engine task: ${CE_TASK_URL}"

                        ANALYSIS_ID=""
                        for i in $(seq 1 30); do
                            TASK_JSON=$(curl -sf -u "${SONAR_TOKEN}:" "${CE_TASK_URL}")
                            TASK_STATUS=$(echo "${TASK_JSON}" | jq -r '.task.status')
                            echo "Attempt ${i}: Task status = ${TASK_STATUS}"
                            if [ "${TASK_STATUS}" = "SUCCESS" ]; then
                                ANALYSIS_ID=$(echo "${TASK_JSON}" | jq -r '.task.analysisId')
                                break
                            elif [ "${TASK_STATUS}" = "FAILED" ] || [ "${TASK_STATUS}" = "CANCELED" ]; then
                                echo "SonarQube analysis task failed!"
                                exit 1
                            fi
                            sleep 2
                        done

                        if [ -z "${ANALYSIS_ID}" ]; then
                            echo "Timed out waiting for SonarQube analysis."
                            exit 1
                        fi

                        QG_STATUS=$(curl -sf -u "${SONAR_TOKEN}:" \
                          "${SONAR_HOST_URL}/api/qualitygates/project_status?analysisId=${ANALYSIS_ID}" \
                          | jq -r '.projectStatus.status')
                        echo "SonarQube Quality Gate Status: ${QG_STATUS}"
                        if [ "${QG_STATUS}" != "OK" ]; then
                            echo "Quality Gate failed with status: ${QG_STATUS}"
                            exit 1
                        fi
                    '''
                }
            }
        }

        stage('Build Docker Image') {
            steps {
                sh '''
                    set -e
                    docker build -t "${DOCKER_IMAGE}:${IMAGE_TAG}" -t "${DOCKER_IMAGE}:latest" .
                '''
            }
        }

        stage('Trivy Docker Image Scan') {
            steps {
                sh '''
                    set -e
                    trivy image \
                      --severity HIGH,CRITICAL \
                      --ignore-unfixed \
                      --format table \
                      --output reports/trivy-image-report.txt \
                      "${DOCKER_IMAGE}:${IMAGE_TAG}"
                    cat reports/trivy-image-report.txt
                '''
            }
        }

        stage('Push Image to Docker Hub') {
            steps {
                withCredentials([usernamePassword(
                    credentialsId: 'dockerhub-creds',
                    usernameVariable: 'DOCKER_USER',
                    passwordVariable: 'DOCKER_PASS'
                )]) {
                    sh '''
                        set -e
                        echo "${DOCKER_PASS}" | docker login -u "${DOCKER_USER}" --password-stdin
                        docker push "${DOCKER_IMAGE}:${IMAGE_TAG}"
                        docker push "${DOCKER_IMAGE}:latest"
                    '''
                }
            }
        }
    }

    post {
        always {
            sh 'docker logout || true'
            junit allowEmptyResults: true, testResults: 'reports/junit.xml'
            archiveArtifacts artifacts: 'reports/**', allowEmptyArchive: true
        }
        success {
            echo "Pipeline succeeded! Published ${DOCKER_IMAGE}:${IMAGE_TAG} and :latest"
        }
        failure {
            echo "Pipeline failed. Review console output and archived security/test reports."
        }
    }
}
