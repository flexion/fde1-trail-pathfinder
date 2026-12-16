# Deployment: the seven answers

What a platform engineer will ask before this app can run, answered in plain sentences. Describes patterns, not
specifics: no hostnames, IPs or account details. Started 2026-12-14.

## 1. What does it need to run: CPU, memory, GPU?

Current container configuration: 0.5 vCPU, 1 GB memory, ARM64, no GPU. It will autoscale with user load.

## 2. Is it stateless?

Yes. It keeps no user data and has no database. Everything it needs is built into the image.

## 3. What is your health endpoint?

`/health`. It is also the health check the ECS load balancer uses.

## 4. Where do secrets come from?

None needed today. If one is needed later, it goes in AWS Secrets Manager with rotation enabled. The app reaches Bedrock through its task role, not a key.

## 5. How do you roll back?

The standard ECS rollback. If a new deployment fails its health check, ECS rolls back automatically. A manual rollback redeploys the previous task definition revision.

## 6. What is your traffic shape?

Not known yet. It depends on how many people use the career explorer. Each request takes about 14 seconds on average and 30 seconds at the 95th percentile (measured on 50 test inputs).

## 7. What does it call, and on which hosts?

Amazon Bedrock only, for the Claude Haiku 5.5 model and Titan embeddings, through a VPC endpoint in production. It calls nothing else and has no internal dependencies.
