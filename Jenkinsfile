// Declarative pipeline for Jenkins (manual trigger is fine). Needs on the agent:
// python3, docker, kind, kubectl. Create a "Secret text" credential with id scm-4046-jwt-secret.
pipeline {
  agent any
  options { timestamps(); disableConcurrentBuilds() }
  parameters {
    string(name: 'TAG', defaultValue: '1.0.0', description: 'Image version tag')
  }
  environment {
    KIND_CLUSTER = 'scm-4046'
    JWT_SECRET   = credentials('scm-4046-jwt-secret')   // masked in the console log
  }
  stages {
    stage('Checkout') {
      steps { checkout scm; sh 'git log -1 --format="commit %H%nsubject %s"' }
    }
    stage('Install and generate stubs') {
      steps {
        sh '''
          python3 -m venv .venv
          . .venv/bin/activate
          pip install -q -r requirements-dev.txt
          ./scripts/gen_proto.sh
        '''
      }
    }
    stage('Test') {
      steps { sh '. .venv/bin/activate && python -m pytest tests -v -p no:cacheprovider --junitxml=test-results.xml' }
      post { always { junit allowEmptyResults: true, testResults: 'test-results.xml' } }
    }
    stage('Build images') {
      steps {
        sh '''
          docker build -f availability-service/Dockerfile -t scm-4046-availability-service:${TAG} .
          docker build -f loan-service/Dockerfile -t scm-4046-loan-service:${TAG} .
        '''
      }
    }
    stage('Load into kind') {
      steps {
        sh '''
          kind get clusters | grep -qx ${KIND_CLUSTER} || kind create cluster --name ${KIND_CLUSTER}
          kubectl config use-context kind-${KIND_CLUSTER}
          kind load docker-image scm-4046-availability-service:${TAG} scm-4046-loan-service:${TAG} --name ${KIND_CLUSTER}
        '''
      }
    }
    stage('Deploy') {
      steps { sh 'TAG=${TAG} ./scripts/deploy_k8s.sh' }
    }
    stage('Smoke test') {
      steps { sh '. .venv/bin/activate && ./scripts/smoke_k8s.sh' }
    }
  }
  post {
    success { echo "Deployed tag ${params.TAG} to namespace scm-4046" }
    failure { echo 'Pipeline failed - later stages were skipped; see the log above.' }
  }
}
