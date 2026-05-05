import { Router, type IRouter } from "express";
import healthRouter from "./health";
import keepaliveRouter from "./keepalive";
import accountsRouter from "./accounts";
import settingsRouter from "./settings";
import botRouter from "./bot";
import swapsRouter from "./swaps";

const router: IRouter = Router();

router.use(healthRouter);
router.use(keepaliveRouter);
router.use(accountsRouter);
router.use(settingsRouter);
router.use(botRouter);
router.use(swapsRouter);

export default router;
